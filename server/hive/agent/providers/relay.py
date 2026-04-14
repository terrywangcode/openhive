"""Relay-backed provider that proxies model calls through a trusted gateway path."""

from __future__ import annotations

from typing import Protocol

from hive.agent.providers import MODEL_REGISTRY
from hive.agent.providers.base import LLMProvider, LLMResponse


class RelayChatClient(Protocol):
    async def chat(
        self,
        *,
        model: str,
        messages: list[dict],
        max_tokens: int,
        temperature: float = 0.3,
        tools: list[dict] | None = None,
    ) -> LLMResponse: ...


class RelayProvider(LLMProvider):
    """LLMProvider adapter that routes chat through a gateway relay client."""

    def __init__(self, model: str, relay_client: RelayChatClient):
        self.model = model
        self._relay_client = relay_client
        self._info: dict = MODEL_REGISTRY[model]

    async def chat(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        temperature: float = 0.3,
        max_tokens: int = 4096,
    ) -> LLMResponse:
        return await self._relay_client.chat(
            model=self.model,
            messages=messages,
            max_tokens=max_tokens,
            temperature=temperature,
            tools=tools,
        )

    def count_tokens(self, messages: list[dict]) -> int:
        total_chars = sum(len(str(m.get("content", ""))) for m in messages)
        return int(total_chars / 3)

    @property
    def context_window(self) -> int:
        return self._info["context_window"]

    @property
    def max_output_tokens(self) -> int:
        return self._info.get("max_output", 4096)
