"""LLMClient — thin wrapper used by HiveAgent to call the LLM."""

from hive.agent.config import LLMConfig
from hive.agent.providers import create_provider
from hive.agent.providers.base import LLMProvider, LLMResponse


class LLMClient:
    """Agent-facing LLM client. Selects the correct Provider from LLMConfig."""

    def __init__(self, config: LLMConfig, api_key: str | None = None):
        self.config = config
        self.provider: LLMProvider = create_provider(config.model, api_key=api_key)

    async def chat(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
    ) -> LLMResponse:
        return await self.provider.chat(
            messages,
            tools,
            temperature=self.config.temperature,
            max_tokens=self.config.max_tokens,
        )

    @property
    def context_window(self) -> int:
        return self.provider.context_window

    def count_tokens(self, messages: list[dict]) -> int:
        return self.provider.count_tokens(messages)
