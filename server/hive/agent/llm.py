"""LLMClient — thin wrapper used by HiveAgent to call the LLM.

Adds exponential-backoff retry and optional model fallback on top of the
raw provider call.  Retry/fallback config lives in LLMConfig.retry_config
and LLMConfig.fallback_model respectively.

When a ``RateLimitBackend`` and ``RateLimitConfig`` are provided, the client
checks per-model request + token budgets before each call, and records
consumed tokens after a successful response.
"""

from __future__ import annotations

import asyncio
import random
from typing import TYPE_CHECKING

import structlog

from hive.agent.config import LLMConfig
from hive.agent.providers import create_provider
from hive.agent.providers.base import LLMProvider, LLMResponse
from hive.errors import ProviderError, RateLimitError
from hive.tracing import span

if TYPE_CHECKING:
    from hive.agent.providers.relay import RelayChatClient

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
    """Agent-facing LLM client. Selects the correct Provider from LLMConfig.

    Args:
        config: LLM configuration (model, temperature, retry, fallback).
        api_key: API key for the provider.
        rate_limit_backend: Optional pluggable rate-limit backend.
        rate_limit_config: Optional per-project rate-limit config.
        rate_limit_key_prefix: Prefix for rate-limit keys (e.g. project_id).
    """

    def __init__(
        self,
        config: LLMConfig,
        api_key: str | None = None,
        relay_client: RelayChatClient | None = None,
        rate_limit_backend: object | None = None,
        rate_limit_config: object | None = None,
        rate_limit_key_prefix: str = "",
    ):
        self.config = config
        self._api_key = api_key
        if relay_client is None:
            self.provider = create_provider(config, api_key=api_key)
            self._fallback_provider = (
                create_provider(
                    LLMConfig(
                        model=config.fallback_model,
                        provider=config.provider,
                    ),
                    api_key=api_key,
                )
                if config.fallback_model
                else None
            )
        else:
            from hive.agent.providers.relay import RelayProvider

            self.provider = RelayProvider(config.model, relay_client)
            self._fallback_provider = (
                RelayProvider(config.fallback_model, relay_client) if config.fallback_model else None
            )
        self._rate_backend = rate_limit_backend
        self._rate_config = rate_limit_config
        self._rate_key_prefix = rate_limit_key_prefix

    async def chat(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
    ) -> LLMResponse:
        async with span("llm.chat", model=self.config.model):
            self._check_rate_limit()
            response = await self._chat_with_retry(messages, tools)
            self._record_tokens(response)
            return response

    def _check_rate_limit(self) -> None:
        """Raise RateLimitError if request or token budget is exhausted."""
        rate_backend = getattr(self, "_rate_backend", None)
        rate_config = getattr(self, "_rate_config", None)
        rate_key_prefix = getattr(self, "_rate_key_prefix", "")

        if rate_backend is None or rate_config is None:
            return

        from hive.gateway.rate_limiter import RateLimitBackend, RateLimitConfig

        backend: RateLimitBackend = rate_backend  # type: ignore[assignment]
        config: RateLimitConfig = rate_config  # type: ignore[assignment]

        model = self.config.model
        policy = config.policy_for(model)
        key = f"{rate_key_prefix}:{model}" if rate_key_prefix else model

        if not backend.check_request(key, policy):
            retry = backend.retry_after(key)
            raise RateLimitError(
                f"Request rate limit exceeded for model {model!r}",
                retry_after=retry,
            )

        if not backend.check_tokens(key, policy):
            raise RateLimitError(
                f"Token budget exhausted for model {model!r}",
                retry_after=60,
            )

    def _record_tokens(self, response: LLMResponse) -> None:
        """Record token usage against the budget after a successful call."""
        rate_backend = getattr(self, "_rate_backend", None)
        rate_config = getattr(self, "_rate_config", None)
        rate_key_prefix = getattr(self, "_rate_key_prefix", "")

        if rate_backend is None or rate_config is None:
            return

        from hive.gateway.rate_limiter import RateLimitBackend

        backend: RateLimitBackend = rate_backend  # type: ignore[assignment]
        model = self.config.model
        key = f"{rate_key_prefix}:{model}" if rate_key_prefix else model

        total_tokens = response.usage.total_tokens if hasattr(response, "usage") else 0
        if total_tokens > 0:
            backend.record_tokens(key, total_tokens)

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
