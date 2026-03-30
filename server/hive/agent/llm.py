"""LLMClient — thin wrapper used by HiveAgent to call the LLM.

Adds exponential-backoff retry and optional model fallback on top of the
raw provider call.  Retry/fallback config lives in LLMConfig.retry_config
and LLMConfig.fallback_model respectively.
"""

from __future__ import annotations

import asyncio
import random

import structlog

from hive.agent.config import LLMConfig
from hive.agent.providers import create_provider
from hive.agent.providers.base import LLMProvider, LLMResponse
from hive.errors import ProviderError
from hive.tracing import span

logger = structlog.get_logger("hive.agent.llm")

# HTTP status codes that are safe to retry.
_RETRYABLE_STATUS_CODES: frozenset[int] = frozenset({429, 500, 502, 503, 504})


def _is_retryable(exc: Exception) -> bool:
    """Return True if the exception represents a transient failure worth retrying."""
    if isinstance(exc, ProviderError):
        sc = exc.status_code
        if sc is None:
            # No status code → connection error or timeout wrapped by the provider.
            return True
        return sc in _RETRYABLE_STATUS_CODES
    return False


class LLMClient:
    """Agent-facing LLM client. Selects the correct Provider from LLMConfig."""

    def __init__(self, config: LLMConfig, api_key: str | None = None):
        self.config = config
        self._api_key = api_key
        self.provider: LLMProvider = create_provider(config.model, api_key=api_key)
        self._fallback_provider: LLMProvider | None = (
            create_provider(config.fallback_model, api_key=api_key)
            if config.fallback_model
            else None
        )

    async def chat(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
    ) -> LLMResponse:
        async with span("llm.chat", model=self.config.model):
            return await self._chat_with_retry(messages, tools)

    async def _chat_with_retry(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
    ) -> LLMResponse:
        retry_cfg = self.config.retry_config

        async def _call(provider: LLMProvider) -> LLMResponse:
            return await provider.chat(
                messages,
                tools,
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
            )

        last_exc: Exception | None = None

        for attempt in range(retry_cfg.max_retries + 1):
            if attempt > 0:
                raw_delay = min(retry_cfg.base_delay * (2 ** (attempt - 1)), retry_cfg.max_delay)
                delay = raw_delay + random.uniform(0, 0.1 * raw_delay)
                logger.info(
                    "llm.retry",
                    attempt=attempt,
                    max_retries=retry_cfg.max_retries,
                    delay_s=round(delay, 2),
                    error=str(last_exc),
                    model=self.config.model,
                )
                await asyncio.sleep(delay)
            try:
                return await _call(self.provider)
            except Exception as exc:
                if not _is_retryable(exc):
                    raise
                last_exc = exc

        # All retries on primary model exhausted — try fallback once.
        if self._fallback_provider is not None:
            logger.warning(
                "llm.fallback",
                primary=self.config.model,
                fallback=self.config.fallback_model,
                exhausted_retries=retry_cfg.max_retries,
                last_error=str(last_exc),
            )
            return await _call(self._fallback_provider)

        assert last_exc is not None
        raise last_exc

    @property
    def context_window(self) -> int:
        return self.provider.context_window

    def count_tokens(self, messages: list[dict]) -> int:
        return self.provider.count_tokens(messages)
