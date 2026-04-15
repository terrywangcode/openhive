"""Bootstrap helpers for one isolated agent-runtime process.

This module turns the existing agent container HTTP surface into a real
runtime mode by:

- serializing ``AgentConfig`` into an environment-safe payload
- rebuilding a ``HiveAgent`` from environment at process start
- proxying model calls back through the trusted gateway relay

The result is a separate-process runtime that can perform model-backed work
without receiving long-lived vendor API keys in its environment.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from hive.agent.config import (
    AgentConfig,
    DelegationConfig,
    LLMConfig,
    MemoryConfig,
    RateLimitConfig,
    RetryConfig,
)
from hive.agent.providers.base import LLMResponse, TokenUsage, ToolCall
from hive.agent.runtime import HiveAgent
from hive.agent.scope import AgentScope
from hive.container.gateway_relay_client import GatewayRelayClient
from hive.plugins.deployment.factory import build_deployment_plugin
from hive.skills.assignments import normalize_skill_assignments

_DEFAULT_REQUEST_BUDGET = 200
_DEFAULT_INPUT_TOKEN_BUDGET = 400_000
_DEFAULT_OUTPUT_TOKEN_BUDGET = 100_000
_DEFAULT_TOKEN_TTL_SECONDS = 900
_TOKEN_REFRESH_LEEWAY_SECONDS = 30


def encode_agent_config(config: AgentConfig) -> str:
    """Serialize one agent config into a JSON string for env transport."""
    payload = {
        "agent_id": config.agent_id,
        "role": config.role,
        "system_prompt": config.system_prompt,
        "scope": asdict(config.scope),
        "memory_config": asdict(config.memory_config),
        "llm": {
            "model": config.llm.model,
            "max_tokens": config.llm.max_tokens,
            "temperature": config.llm.temperature,
            "provider": config.llm.provider,
            "fallback_model": config.llm.fallback_model,
            "retry_config": asdict(config.llm.retry_config),
        },
        "tools": list(config.tools),
        "skills": [asdict(skill) for skill in config.skills],
        "rate_limits": None if config.rate_limits is None else asdict(config.rate_limits),
        "profile_name": config.profile_name,
        "llm_source": config.llm_source,
        "max_turns": config.max_turns,
        "delegation": asdict(config.delegation),
    }
    return json.dumps(payload)


def decode_agent_config(payload: str, *, workspace_root: Path | None = None) -> AgentConfig:
    """Deserialize one env payload into ``AgentConfig``."""
    data = json.loads(payload)
    memory_path = Path(str(data["memory_config"]["path"]))
    if workspace_root is not None and not memory_path.is_absolute():
        memory_path = workspace_root / memory_path

    rate_limits_raw = data.get("rate_limits")
    rate_limits = None
    if isinstance(rate_limits_raw, dict):
        rate_limits = RateLimitConfig(
            default_rpm=int(rate_limits_raw.get("default_rpm", 60)),
            default_tph=rate_limits_raw.get("default_tph"),
            per_model=dict(rate_limits_raw.get("per_model", {})),
        )

    llm_raw = data["llm"]
    retry_raw = llm_raw.get("retry_config", {})
    delegation_raw = data.get("delegation", {})

    return AgentConfig(
        agent_id=str(data["agent_id"]),
        role=str(data["role"]),
        system_prompt=str(data["system_prompt"]),
        scope=AgentScope(**data["scope"]),
        memory_config=MemoryConfig(
            path=str(memory_path),
            max_tokens=int(data["memory_config"].get("max_tokens", 4000)),
            compact_enabled=bool(data["memory_config"].get("compact_enabled", False)),
            compact_threshold=float(data["memory_config"].get("compact_threshold", 0.75)),
            session_scratch_enabled=bool(data["memory_config"].get("session_scratch_enabled", True)),
            session_scratch_max_tokens=int(data["memory_config"].get("session_scratch_max_tokens", 300)),
            session_scratch_min_messages=int(data["memory_config"].get("session_scratch_min_messages", 6)),
            session_scratch_message_delta=int(data["memory_config"].get("session_scratch_message_delta", 4)),
        ),
        llm=LLMConfig(
            model=str(llm_raw["model"]),
            max_tokens=int(llm_raw.get("max_tokens", 4096)),
            temperature=float(llm_raw.get("temperature", 0.3)),
            provider=llm_raw.get("provider"),
            fallback_model=llm_raw.get("fallback_model"),
            retry_config=RetryConfig(
                max_retries=int(retry_raw.get("max_retries", 3)),
                base_delay=float(retry_raw.get("base_delay", 1.0)),
                max_delay=float(retry_raw.get("max_delay", 30.0)),
            ),
        ),
        tools=[str(tool) for tool in data.get("tools", [])],
        skills=normalize_skill_assignments(data.get("skills", [])),
        rate_limits=rate_limits,
        profile_name=data.get("profile_name"),
        llm_source=data.get("llm_source"),
        max_turns=int(data.get("max_turns", 20)),
        delegation=DelegationConfig(
            allow_child_agents=bool(delegation_raw.get("allow_child_agents", False)),
            max_child_depth=int(delegation_raw.get("max_child_depth", 0)),
            scheduling_mode=str(delegation_raw.get("scheduling_mode", "disabled")),
        ),
    )


class GatewayAgentRelayHTTPClient:
    """Relay client for separated agent runtimes talking to the gateway over HTTP."""

    def __init__(
        self,
        *,
        gateway_client: GatewayRelayClient,
        project_id: str,
        agent_id: str,
        allowed_models: list[str],
        max_requests: int = _DEFAULT_REQUEST_BUDGET,
        max_input_tokens: int = _DEFAULT_INPUT_TOKEN_BUDGET,
        max_output_tokens: int = _DEFAULT_OUTPUT_TOKEN_BUDGET,
        expires_in_seconds: int = _DEFAULT_TOKEN_TTL_SECONDS,
    ) -> None:
        self._gateway_client = gateway_client
        self._project_id = project_id
        self._agent_id = agent_id
        self._allowed_models = list(dict.fromkeys(allowed_models))
        self._max_requests = max_requests
        self._max_input_tokens = max_input_tokens
        self._max_output_tokens = max_output_tokens
        self._expires_in_seconds = expires_in_seconds
        self._token: str | None = None
        self._token_expires_at = 0.0

    async def chat(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        max_tokens: int,
        temperature: float = 0.3,
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMResponse:
        if model not in self._allowed_models:
            raise ValueError(f"Model {model!r} is not allowed for isolated runtime {self._agent_id!r}.")

        payload = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "tools": tools,
        }
        token = await self._get_token()
        try:
            body = await self._gateway_client.chat(token=token, payload=payload)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code != 401:
                raise
            self._token = None
            self._token_expires_at = 0.0
            token = await self._get_token()
            body = await self._gateway_client.chat(token=token, payload=payload)
        return self._deserialize_response(body)

    async def _get_token(self) -> str:
        if self._token and time.time() < self._token_expires_at - _TOKEN_REFRESH_LEEWAY_SECONDS:
            return self._token

        issued = await self._gateway_client.issue_task_token(
            {
                "task_id": self._agent_id,
                "project_id": self._project_id,
                "backend": "agent-runtime",
                "allowed_models": self._allowed_models,
                "max_requests": self._max_requests,
                "max_input_tokens": self._max_input_tokens,
                "max_output_tokens": self._max_output_tokens,
                "expires_in_seconds": self._expires_in_seconds,
            }
        )
        token = issued.get("token")
        expires_at = issued.get("expires_at")
        if not isinstance(token, str) or not token:
            raise RuntimeError("Gateway relay token issuance returned no token.")
        if not isinstance(expires_at, str) or not expires_at:
            raise RuntimeError("Gateway relay token issuance returned no expiry.")
        self._token = token
        self._token_expires_at = datetime.fromisoformat(expires_at).timestamp()
        return token

    @staticmethod
    def _deserialize_response(body: dict[str, Any]) -> LLMResponse:
        usage_raw = body.get("usage", {})
        tool_calls_raw = body.get("tool_calls") or []
        tool_calls = [
            ToolCall(
                id=str(item["id"]),
                name=str(item["name"]),
                arguments=dict(item.get("arguments", {})),
            )
            for item in tool_calls_raw
        ]
        return LLMResponse(
            text=str(body.get("text", "")),
            tool_calls=tool_calls or None,
            usage=TokenUsage(
                input_tokens=int(usage_raw.get("input_tokens", 0)),
                output_tokens=int(usage_raw.get("output_tokens", 0)),
                cache_read_tokens=int(usage_raw.get("cache_read_tokens", 0)),
                cache_write_tokens=int(usage_raw.get("cache_write_tokens", 0)),
            ),
            stop_reason=str(body.get("stop_reason", "stop")),
            raw=dict(body.get("raw", {})),
        )


def build_agent_runtime_from_env() -> tuple[HiveAgent | None, AsyncEngine | None]:
    """Build one ``HiveAgent`` from environment, or return ``(None, None)``."""
    raw_payload = os.getenv("HIVE_AGENT_CONFIG_JSON", "").strip()
    if not raw_payload:
        return None, None

    workspace_value = os.getenv("HIVE_WORKSPACE", "").strip()
    workspace_root = Path(workspace_value) if workspace_value else None
    config = decode_agent_config(raw_payload, workspace_root=workspace_root)
    workspace = (
        workspace_root / "projects"
        if workspace_root is not None and workspace_root != Path("projects")
        else Path("projects")
    )

    database_url = os.getenv("DATABASE_URL", "").strip()
    engine = None
    session_factory = None
    if database_url:
        engine = create_async_engine(database_url, echo=False)
        session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    allowed_models = [config.llm.model]
    if config.llm.fallback_model:
        allowed_models.append(config.llm.fallback_model)
    relay = GatewayAgentRelayHTTPClient(
        gateway_client=GatewayRelayClient(),
        project_id=config.scope.project_id,
        agent_id=config.agent_id,
        allowed_models=allowed_models,
    )
    deployment_plugin, _ = build_deployment_plugin(
        settings=SimpleNamespace(
            hive_deployment_backend=os.getenv("HIVE_DEPLOYMENT_BACKEND", "none"),
            hive_forager_image=os.getenv("HIVE_FORAGER_IMAGE", "openhive-sandbox:dev"),
            hive_k8s_forager_namespace=os.getenv("HIVE_K8S_FORAGER_NAMESPACE", "hive-sandbox"),
        ),
        workspace=workspace,
    )
    agent = HiveAgent(
        config,
        api_key=None,
        llm_relay=relay,
        session_factory=session_factory,
        deployment_plugin=deployment_plugin,
    )
    return agent, engine
