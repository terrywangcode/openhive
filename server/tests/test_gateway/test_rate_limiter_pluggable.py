"""Tests for pluggable rate limiter: RateLimitBackend ABC, InMemoryRateLimitBackend,
RateLimitPolicy, RateLimitConfig, and LLMClient integration."""

from __future__ import annotations

import time
from unittest.mock import AsyncMock, patch

import pytest

from hive.errors import RateLimitError
from hive.gateway.rate_limiter import (
    InMemoryRateLimitBackend,
    RateLimitBackend,
    RateLimitConfig,
    RateLimitPolicy,
)

# ---------------------------------------------------------------------------
# RateLimitPolicy / RateLimitConfig
# ---------------------------------------------------------------------------


def test_rate_limit_policy_defaults():
    p = RateLimitPolicy()
    assert p.requests_per_minute == 60
    assert p.tokens_per_hour is None


def test_rate_limit_config_from_dict():
    data = {
        "default": {"requests_per_minute": 30, "tokens_per_hour": 100_000},
        "per_model": {
            "gpt-4": {"requests_per_minute": 10, "tokens_per_hour": 50_000},
        },
    }
    cfg = RateLimitConfig.from_dict(data)
    assert cfg.default.requests_per_minute == 30
    assert cfg.default.tokens_per_hour == 100_000
    assert cfg.per_model["gpt-4"].requests_per_minute == 10


def test_rate_limit_config_policy_for_falls_back_to_default():
    cfg = RateLimitConfig(
        default=RateLimitPolicy(requests_per_minute=20),
        per_model={"gpt-4": RateLimitPolicy(requests_per_minute=5)},
    )
    assert cfg.policy_for("gpt-4").requests_per_minute == 5
    assert cfg.policy_for("unknown-model").requests_per_minute == 20


def test_rate_limit_config_from_empty_dict():
    cfg = RateLimitConfig.from_dict({})
    assert cfg.default.requests_per_minute == 60
    assert cfg.per_model == {}


# ---------------------------------------------------------------------------
# InMemoryRateLimitBackend — request rate
# ---------------------------------------------------------------------------


def test_inmemory_backend_enforces_rpm():
    backend = InMemoryRateLimitBackend()
    policy = RateLimitPolicy(requests_per_minute=3)
    key = "proj:model"

    assert backend.check_request(key, policy) is True
    assert backend.check_request(key, policy) is True
    assert backend.check_request(key, policy) is True
    # 4th request should be blocked
    assert backend.check_request(key, policy) is False


def test_inmemory_backend_different_keys_independent():
    backend = InMemoryRateLimitBackend()
    policy = RateLimitPolicy(requests_per_minute=1)

    assert backend.check_request("a:m", policy) is True
    assert backend.check_request("a:m", policy) is False
    # Different key still allowed
    assert backend.check_request("b:m", policy) is True


def test_inmemory_backend_per_model_policy_override():
    backend = InMemoryRateLimitBackend()
    config = RateLimitConfig(
        default=RateLimitPolicy(requests_per_minute=100),
        per_model={"slow-model": RateLimitPolicy(requests_per_minute=2)},
    )

    slow_policy = config.policy_for("slow-model")
    key = "proj:slow-model"
    assert backend.check_request(key, slow_policy) is True
    assert backend.check_request(key, slow_policy) is True
    assert backend.check_request(key, slow_policy) is False

    # Default model has higher limit
    fast_policy = config.policy_for("fast-model")
    fast_key = "proj:fast-model"
    for _ in range(100):
        assert backend.check_request(fast_key, fast_policy) is True


# ---------------------------------------------------------------------------
# InMemoryRateLimitBackend — token budget
# ---------------------------------------------------------------------------


def test_inmemory_backend_token_budget_blocks_when_exceeded():
    backend = InMemoryRateLimitBackend()
    policy = RateLimitPolicy(requests_per_minute=100, tokens_per_hour=1000)
    key = "proj:model"

    assert backend.check_tokens(key, policy) is True
    backend.record_tokens(key, 600)
    assert backend.check_tokens(key, policy) is True
    backend.record_tokens(key, 500)
    # Total 1100 > 1000
    assert backend.check_tokens(key, policy) is False


def test_inmemory_backend_token_budget_unlimited():
    backend = InMemoryRateLimitBackend()
    policy = RateLimitPolicy(tokens_per_hour=None)
    key = "proj:model"

    backend.record_tokens(key, 999_999)
    assert backend.check_tokens(key, policy) is True


def test_inmemory_backend_token_window_expires(monkeypatch):
    backend = InMemoryRateLimitBackend()
    policy = RateLimitPolicy(tokens_per_hour=100)
    key = "proj:model"

    backend.record_tokens(key, 100)
    assert backend.check_tokens(key, policy) is False

    # Advance clock past 1h window
    original = time.monotonic
    monkeypatch.setattr(time, "monotonic", lambda: original() + 3601)
    assert backend.check_tokens(key, policy) is True


# ---------------------------------------------------------------------------
# InMemoryRateLimitBackend — retry_after, reset
# ---------------------------------------------------------------------------


def test_inmemory_backend_retry_after():
    backend = InMemoryRateLimitBackend()
    policy = RateLimitPolicy(requests_per_minute=1)
    key = "proj:model"

    backend.check_request(key, policy)
    backend.check_request(key, policy)  # now limited
    assert backend.retry_after(key) > 0


def test_inmemory_backend_retry_after_unknown_key():
    backend = InMemoryRateLimitBackend()
    assert backend.retry_after("unknown") == 0


def test_inmemory_backend_reset():
    backend = InMemoryRateLimitBackend()
    policy = RateLimitPolicy(requests_per_minute=1, tokens_per_hour=100)
    key = "proj:model"

    backend.check_request(key, policy)
    backend.record_tokens(key, 100)
    assert backend.check_request(key, policy) is False
    assert backend.check_tokens(key, policy) is False

    backend.reset(key)
    assert backend.check_request(key, policy) is True
    assert backend.check_tokens(key, policy) is True


# ---------------------------------------------------------------------------
# RateLimitError
# ---------------------------------------------------------------------------


def test_rate_limit_error_attributes():
    err = RateLimitError("too fast", retry_after=42)
    assert str(err) == "too fast"
    assert err.retry_after == 42


def test_rate_limit_error_default_retry_after():
    err = RateLimitError("limited")
    assert err.retry_after == 60


# ---------------------------------------------------------------------------
# RateLimitBackend ABC cannot be instantiated
# ---------------------------------------------------------------------------


def test_backend_abc_cannot_instantiate():
    with pytest.raises(TypeError):
        RateLimitBackend()  # type: ignore[abstract]


# ---------------------------------------------------------------------------
# LLMClient integration with rate limiter
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_llm_client_raises_rate_limit_on_rpm_exceeded():
    from hive.agent.config import LLMConfig
    from hive.agent.llm import LLMClient

    backend = InMemoryRateLimitBackend()
    config = RateLimitConfig(default=RateLimitPolicy(requests_per_minute=1))

    llm_config = LLMConfig(model="qwen3-max")
    client = LLMClient(
        llm_config,
        rate_limit_backend=backend,
        rate_limit_config=config,
        rate_limit_key_prefix="proj1",
    )

    # First call consumes the RPM slot
    backend.check_request("proj1:qwen3-max", config.policy_for("qwen3-max"))

    # Now LLMClient.chat() should raise before calling the provider
    with pytest.raises(RateLimitError, match="Request rate limit exceeded"):
        await client.chat([{"role": "user", "content": "hi"}])


@pytest.mark.asyncio
async def test_llm_client_raises_rate_limit_on_token_budget():
    from hive.agent.config import LLMConfig
    from hive.agent.llm import LLMClient

    backend = InMemoryRateLimitBackend()
    config = RateLimitConfig(default=RateLimitPolicy(requests_per_minute=100, tokens_per_hour=500))

    llm_config = LLMConfig(model="qwen3-max")
    client = LLMClient(
        llm_config,
        rate_limit_backend=backend,
        rate_limit_config=config,
        rate_limit_key_prefix="proj1",
    )

    # Exhaust the token budget
    backend.record_tokens("proj1:qwen3-max", 600)

    with pytest.raises(RateLimitError, match="Token budget exhausted"):
        await client.chat([{"role": "user", "content": "hi"}])


@pytest.mark.asyncio
async def test_llm_client_records_tokens_after_success():
    from hive.agent.config import LLMConfig
    from hive.agent.llm import LLMClient
    from hive.agent.providers.base import LLMResponse, TokenUsage

    backend = InMemoryRateLimitBackend()
    config = RateLimitConfig(default=RateLimitPolicy(requests_per_minute=100, tokens_per_hour=10000))

    llm_config = LLMConfig(model="qwen3-max")
    client = LLMClient(
        llm_config,
        rate_limit_backend=backend,
        rate_limit_config=config,
        rate_limit_key_prefix="proj1",
    )

    mock_response = LLMResponse(
        text="hello",
        tool_calls=None,
        usage=TokenUsage(input_tokens=100, output_tokens=50),
        stop_reason="stop",
    )

    with patch.object(client.provider, "chat", new_callable=AsyncMock, return_value=mock_response):
        await client.chat([{"role": "user", "content": "hi"}])

    # Verify tokens were recorded (150 from the call above)
    policy = config.policy_for("qwen3-max")
    # Record 9851 more tokens (total 10001 with the 150 already recorded)
    backend.record_tokens("proj1:qwen3-max", 9851)
    assert backend.check_tokens("proj1:qwen3-max", policy) is False


@pytest.mark.asyncio
async def test_llm_client_works_without_rate_limiter():
    """Backward compat: LLMClient without rate limiter works fine."""
    from hive.agent.config import LLMConfig
    from hive.agent.llm import LLMClient
    from hive.agent.providers.base import LLMResponse, TokenUsage

    llm_config = LLMConfig(model="qwen3-max")
    client = LLMClient(llm_config)

    mock_response = LLMResponse(
        text="ok",
        tool_calls=None,
        usage=TokenUsage(input_tokens=10, output_tokens=5),
        stop_reason="stop",
    )

    with patch.object(client.provider, "chat", new_callable=AsyncMock, return_value=mock_response):
        result = await client.chat([{"role": "user", "content": "hi"}])
        assert result.text == "ok"


# ---------------------------------------------------------------------------
# Backward compat: GatewayRateLimiter still works
# ---------------------------------------------------------------------------


def test_gateway_rate_limiter_backward_compat():
    """Existing GatewayRateLimiter is unchanged after refactor."""
    from hive.gateway.rate_limiter import GatewayRateLimiter

    gl = GatewayRateLimiter(user_limit=2, group_limit=100)
    assert gl.check_user("sender_1") is True
    assert gl.check_user("sender_1") is True
    assert gl.check_user("sender_1") is False
