"""Sandbox client for the gateway's internal dev-task relay endpoints."""

from __future__ import annotations

import os
from typing import Any

import httpx


class GatewayRelayClient:
    """Thin HTTP client for gateway-issued task tokens and relay chat calls."""

    def __init__(
        self,
        *,
        gateway_url: str | None = None,
        internal_secret: str | None = None,
        timeout_seconds: float = 10.0,
    ) -> None:
        self._gateway_url = (gateway_url or os.getenv("HIVE_GATEWAY_URL", "http://127.0.0.1:8080")).rstrip("/")
        self._internal_secret = internal_secret or os.getenv("HIVE_INTERNAL_SECRET", "dev-task-internal-secret")
        self._timeout = timeout_seconds

    @property
    def gateway_url(self) -> str:
        return self._gateway_url

    @property
    def relay_chat_url(self) -> str:
        return f"{self._gateway_url}/api/internal/llm-relay/chat"

    async def issue_task_token(self, payload: dict[str, Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.post(
                f"{self._gateway_url}/api/internal/dev-task-tokens",
                headers={"X-Internal-Secret": self._internal_secret},
                json=payload,
            )
            response.raise_for_status()
            return response.json()

    async def chat(self, *, token: str, payload: dict[str, Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.post(
                f"{self._gateway_url}/api/internal/llm-relay/chat",
                headers={"Authorization": f"Bearer {token}"},
                json=payload,
            )
            response.raise_for_status()
            return response.json()
