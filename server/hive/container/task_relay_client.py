"""Gateway-issued task relay client shared by isolated runtime surfaces."""

from __future__ import annotations

import time
from datetime import datetime
from typing import Any

import httpx

from hive.agent.providers.base import LLMResponse, TokenUsage, ToolCall
from hive.container.gateway_relay_client import GatewayRelayClient

_DEFAULT_REQUEST_BUDGET = 200
_DEFAULT_INPUT_TOKEN_BUDGET = 400_000
_DEFAULT_OUTPUT_TOKEN_BUDGET = 100_000
_DEFAULT_TOKEN_TTL_SECONDS = 900
_TOKEN_REFRESH_LEEWAY_SECONDS = 30


class GatewayTaskRelayHTTPClient:
    """Bound HTTP relay client for one task-scoped isolated runtime."""

    def __init__(
        self,
        *,
        gateway_client: GatewayRelayClient,
        task_id: str,
        project_id: str,
        backend: str,
        allowed_models: list[str],
        max_requests: int = _DEFAULT_REQUEST_BUDGET,
        max_input_tokens: int = _DEFAULT_INPUT_TOKEN_BUDGET,
        max_output_tokens: int = _DEFAULT_OUTPUT_TOKEN_BUDGET,
        expires_in_seconds: int = _DEFAULT_TOKEN_TTL_SECONDS,
    ) -> None:
        self._gateway_client = gateway_client
        self._task_id = task_id
        self._project_id = project_id
        self._backend = backend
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
            raise ValueError(f"Model {model!r} is not allowed for {self._backend!r} task {self._task_id!r}.")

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
        return self.deserialize_response(body)

    async def _get_token(self) -> str:
        if self._token and time.time() < self._token_expires_at - _TOKEN_REFRESH_LEEWAY_SECONDS:
            return self._token

        issued = await self._gateway_client.issue_task_token(
            {
                "task_id": self._task_id,
                "project_id": self._project_id,
                "backend": self._backend,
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
    def deserialize_response(body: dict[str, Any]) -> LLMResponse:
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
