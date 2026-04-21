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
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from hive.agent.config import (
    AgentConfig,
    DelegationConfig,
    LLMConfig,
    MemoryConfig,
    RateLimitConfig,
    RetryConfig,
)
from hive.agent.runtime import HiveAgent
from hive.agent.scope import AgentScope
from hive.container.gateway_relay_client import GatewayRelayClient
from hive.container.task_relay_client import GatewayTaskRelayHTTPClient
from hive.plugins.deployment.factory import build_deployment_plugin
from hive.plugins.evolution.factory import resolve_project_evolution_plugin
from hive.runtime_workspace import projects_root_from_workspace_root, resolve_runtime_path
from hive.skills.assignments import normalize_skill_assignments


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
    projects_root = projects_root_from_workspace_root(workspace_root)
    memory_path = resolve_runtime_path(memory_path, projects_root=projects_root)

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


def build_agent_runtime_from_env() -> tuple[HiveAgent | None, AsyncEngine | None]:
    """Build one ``HiveAgent`` from environment, or return ``(None, None)``."""
    raw_payload = os.getenv("HIVE_AGENT_CONFIG_JSON", "").strip()
    if not raw_payload:
        return None, None

    workspace_value = os.getenv("HIVE_WORKSPACE", "").strip()
    workspace_root = Path(workspace_value) if workspace_value else None
    config = decode_agent_config(raw_payload, workspace_root=workspace_root)
    workspace = projects_root_from_workspace_root(workspace_root)

    database_url = os.getenv("DATABASE_URL", "").strip()
    engine = None
    session_factory = None
    if database_url:
        engine = create_async_engine(database_url, echo=False)
        session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    allowed_models = [config.llm.model]
    if config.llm.fallback_model:
        allowed_models.append(config.llm.fallback_model)
    relay = GatewayTaskRelayHTTPClient(
        gateway_client=GatewayRelayClient(),
        project_id=config.scope.project_id,
        task_id=config.agent_id,
        backend="agent-runtime",
        allowed_models=allowed_models,
    )
    deployment_plugin, _ = build_deployment_plugin(
        settings=SimpleNamespace(
            hive_deployment_backend=os.getenv("HIVE_DEPLOYMENT_BACKEND", "none"),
            hive_pipeline_image=os.getenv("HIVE_PIPELINE_IMAGE", "openhive-sandbox:dev"),
            hive_k8s_pipeline_namespace=os.getenv("HIVE_K8S_PIPELINE_NAMESPACE", "hive-sandbox"),
        ),
        workspace=workspace,
    )
    agent = HiveAgent(
        config,
        api_key=None,
        llm_relay=relay,
        evolution_plugin=resolve_project_evolution_plugin(
            project_id=config.scope.project_id,
            workspace=workspace,
        ),
        session_factory=session_factory,
        deployment_plugin=deployment_plugin,
    )
    return agent, engine
