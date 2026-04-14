"""Tests for LLMClient retry + model fallback logic (#52)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hive.agent.config import LLMConfig, RetryConfig
from hive.agent.llm import LLMClient, _is_retryable
from hive.agent.providers.base import LLMResponse, TokenUsage
from hive.errors import ProviderError

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_response(text: str = "ok") -> LLMResponse:
    return LLMResponse(
        text=text,
        tool_calls=None,
        usage=TokenUsage(input_tokens=10, output_tokens=5),
        stop_reason="stop",
    )


def _make_client(
    model: str = "test-model",
    fallback_model: str | None = None,
    max_retries: int = 3,
    base_delay: float = 0.0,  # zero delay for fast tests
    max_delay: float = 0.0,
) -> LLMClient:
    cfg = LLMConfig(
        model=model,
        fallback_model=fallback_model,
        retry_config=RetryConfig(max_retries=max_retries, base_delay=base_delay, max_delay=max_delay),
    )
    client = LLMClient.__new__(LLMClient)
    client.config = cfg
    client._api_key = None
    client.provider = AsyncMock()
    client._fallback_provider = AsyncMock() if fallback_model else None
    return client


def test_llm_client_passes_full_config_into_provider_factory() -> None:
    cfg = LLMConfig(model="custom-primary", provider="qwen")
    primary_provider = MagicMock()

    with patch("hive.agent.llm.create_provider", return_value=primary_provider) as create_provider_mock:
        client = LLMClient(cfg, api_key="sk-test")

    assert client.provider is primary_provider
    create_provider_mock.assert_called_once_with(cfg, api_key="sk-test")


def test_llm_client_builds_fallback_provider_with_explicit_provider() -> None:
    cfg = LLMConfig(model="custom-primary", provider="qwen", fallback_model="custom-fallback")
    primary_provider = MagicMock()
    fallback_provider = MagicMock()

    with patch(
        "hive.agent.llm.create_provider",
        side_effect=[primary_provider, fallback_provider],
    ) as create_provider_mock:
        client = LLMClient(cfg, api_key="sk-test")

    assert client.provider is primary_provider
    assert client._fallback_provider is fallback_provider
    assert create_provider_mock.call_count == 2
    assert create_provider_mock.call_args_list[0].args[0] is cfg

    fallback_cfg = create_provider_mock.call_args_list[1].args[0]
    assert isinstance(fallback_cfg, LLMConfig)
    assert fallback_cfg.model == "custom-fallback"
    assert fallback_cfg.provider == "qwen"


def test_llm_client_fallback_preserves_provider_autodetect_when_unset() -> None:
    cfg = LLMConfig(model="qwen3-max", fallback_model="deepseek-chat")

    with patch(
        "hive.agent.llm.create_provider",
        side_effect=[MagicMock(), MagicMock()],
    ) as create_provider_mock:
        LLMClient(cfg, api_key="sk-test")

    fallback_cfg = create_provider_mock.call_args_list[1].args[0]
    assert isinstance(fallback_cfg, LLMConfig)
    assert fallback_cfg.model == "deepseek-chat"
    assert fallback_cfg.provider is None


def test_llm_client_uses_relay_provider_without_creating_direct_provider() -> None:
    cfg = LLMConfig(model="qwen3-max", fallback_model="deepseek-chat")
    relay_client = AsyncMock()

    with patch("hive.agent.llm.create_provider") as create_provider_mock:
        client = LLMClient(cfg, relay_client=relay_client)

    assert client.provider.__class__.__name__ == "RelayProvider"
    assert client._fallback_provider is not None
    create_provider_mock.assert_not_called()


# ---------------------------------------------------------------------------
# _is_retryable
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("status_code,expected", [
    (429, True),
    (500, True),
    (502, True),
    (503, True),
    (504, True),
    (400, False),
    (401, False),
    (403, False),
    (404, False),
])
def test_is_retryable_by_status_code(status_code: int, expected: bool) -> None:
    exc = ProviderError("error", status_code=status_code)
    assert _is_retryable(exc) == expected


def test_is_retryable_no_status_code_is_true() -> None:
    """ProviderError without status_code = connection/timeout → retryable."""
    exc = ProviderError("connection refused")
    assert _is_retryable(exc) is True


def test_is_retryable_non_provider_error_is_false() -> None:
    assert _is_retryable(ValueError("oops")) is False
    assert _is_retryable(RuntimeError("boom")) is False


# ---------------------------------------------------------------------------
# Retry behaviour
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_success_on_first_attempt_no_retry() -> None:
    client = _make_client(max_retries=3)
    client.provider.chat = AsyncMock(return_value=_make_response())

    result = await client.chat([{"role": "user", "content": "hi"}])

    assert result.text == "ok"
    client.provider.chat.assert_called_once()


@pytest.mark.asyncio
async def test_retries_on_429_then_succeeds() -> None:
    client = _make_client(max_retries=3, base_delay=0.0)
    client.provider.chat = AsyncMock(
        side_effect=[
            ProviderError("rate limit", status_code=429),
            ProviderError("rate limit", status_code=429),
            _make_response("retried ok"),
        ]
    )

    with patch("hive.agent.llm.asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
        result = await client.chat([])

    assert result.text == "retried ok"
    assert client.provider.chat.call_count == 3
    assert mock_sleep.call_count == 2


@pytest.mark.asyncio
async def test_retries_on_503_then_succeeds() -> None:
    client = _make_client(max_retries=2, base_delay=0.0)
    client.provider.chat = AsyncMock(
        side_effect=[
            ProviderError("service unavailable", status_code=503),
            _make_response("ok"),
        ]
    )

    with patch("hive.agent.llm.asyncio.sleep", new_callable=AsyncMock):
        result = await client.chat([])

    assert result.text == "ok"
    assert client.provider.chat.call_count == 2


@pytest.mark.asyncio
async def test_retries_on_connection_error_no_status_code() -> None:
    client = _make_client(max_retries=2, base_delay=0.0)
    client.provider.chat = AsyncMock(
        side_effect=[
            ProviderError("connection refused"),  # no status_code → retryable
            _make_response("ok"),
        ]
    )

    with patch("hive.agent.llm.asyncio.sleep", new_callable=AsyncMock):
        result = await client.chat([])

    assert result.text == "ok"
    assert client.provider.chat.call_count == 2


@pytest.mark.asyncio
async def test_non_retryable_error_raised_immediately() -> None:
    """400/401 errors must NOT be retried."""
    for status_code in (400, 401, 403):
        client = _make_client(max_retries=3, base_delay=0.0)
        client.provider.chat = AsyncMock(
            side_effect=ProviderError("auth error", status_code=status_code)
        )

        with patch("hive.agent.llm.asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
            with pytest.raises(ProviderError):
                await client.chat([])

        client.provider.chat.assert_called_once()  # only 1 attempt
        mock_sleep.assert_not_called()


@pytest.mark.asyncio
async def test_non_provider_error_raised_immediately() -> None:
    client = _make_client(max_retries=3, base_delay=0.0)
    client.provider.chat = AsyncMock(side_effect=RuntimeError("unexpected"))

    with pytest.raises(RuntimeError, match="unexpected"):
        await client.chat([])

    client.provider.chat.assert_called_once()


@pytest.mark.asyncio
async def test_exponential_delay_values() -> None:
    """Sleep durations follow base_delay * 2^(attempt-1), capped at max_delay."""
    client = _make_client(max_retries=3, base_delay=1.0, max_delay=10.0)
    client.provider.chat = AsyncMock(
        side_effect=[
            ProviderError("err", status_code=503),
            ProviderError("err", status_code=503),
            ProviderError("err", status_code=503),
            _make_response("ok"),
        ]
    )

    sleep_args: list[float] = []

    async def capture_sleep(delay: float) -> None:
        sleep_args.append(delay)

    with patch("hive.agent.llm.asyncio.sleep", side_effect=capture_sleep):
        await client.chat([])

    assert len(sleep_args) == 3
    # Attempt 1: base=1.0*2^0=1.0, attempt 2: 1.0*2^1=2.0, attempt 3: 1.0*2^2=4.0
    # With jitter: delay ∈ [base, base * 1.1]
    assert 1.0 <= sleep_args[0] <= 1.1
    assert 2.0 <= sleep_args[1] <= 2.2
    assert 4.0 <= sleep_args[2] <= 4.4


@pytest.mark.asyncio
async def test_delay_capped_at_max_delay() -> None:
    client = _make_client(max_retries=4, base_delay=10.0, max_delay=15.0)
    client.provider.chat = AsyncMock(
        side_effect=[
            ProviderError("err", status_code=503),
            ProviderError("err", status_code=503),
            ProviderError("err", status_code=503),
            ProviderError("err", status_code=503),
            _make_response("ok"),
        ]
    )

    sleep_args: list[float] = []

    async def capture_sleep(delay: float) -> None:
        sleep_args.append(delay)

    with patch("hive.agent.llm.asyncio.sleep", side_effect=capture_sleep):
        await client.chat([])

    for d in sleep_args:
        assert d <= 15.0 * 1.1  # max_delay + max jitter


# ---------------------------------------------------------------------------
# Fallback model
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_fallback_called_after_primary_exhausted() -> None:
    client = _make_client(max_retries=2, base_delay=0.0, fallback_model="fallback-model")
    client.provider.chat = AsyncMock(side_effect=ProviderError("err", status_code=503))
    client._fallback_provider.chat = AsyncMock(return_value=_make_response("fallback ok"))

    with patch("hive.agent.llm.asyncio.sleep", new_callable=AsyncMock):
        result = await client.chat([])

    assert result.text == "fallback ok"
    assert client.provider.chat.call_count == 3  # initial + 2 retries
    client._fallback_provider.chat.assert_called_once()


@pytest.mark.asyncio
async def test_fallback_not_called_if_primary_succeeds() -> None:
    client = _make_client(max_retries=2, base_delay=0.0, fallback_model="fallback-model")
    client.provider.chat = AsyncMock(return_value=_make_response("primary ok"))
    client._fallback_provider.chat = AsyncMock(return_value=_make_response("fallback ok"))

    result = await client.chat([])

    assert result.text == "primary ok"
    client._fallback_provider.chat.assert_not_called()


@pytest.mark.asyncio
async def test_primary_exhausted_no_fallback_raises_original_error() -> None:
    client = _make_client(max_retries=2, base_delay=0.0)
    err = ProviderError("rate limited", status_code=429)
    client.provider.chat = AsyncMock(side_effect=err)

    with patch("hive.agent.llm.asyncio.sleep", new_callable=AsyncMock):
        with pytest.raises(ProviderError, match="rate limited"):
            await client.chat([])

    assert client.provider.chat.call_count == 3  # initial + 2 retries


@pytest.mark.asyncio
async def test_fallback_warning_logged() -> None:
    client = _make_client(max_retries=1, base_delay=0.0, fallback_model="backup-model")
    client.provider.chat = AsyncMock(side_effect=ProviderError("err", status_code=503))
    client._fallback_provider.chat = AsyncMock(return_value=_make_response("fb"))
    client.config.fallback_model = "backup-model"

    with patch("hive.agent.llm.asyncio.sleep", new_callable=AsyncMock):
        with patch("hive.agent.llm.logger") as mock_logger:
            await client.chat([])

    mock_logger.warning.assert_called_once()
    call_kwargs = mock_logger.warning.call_args
    assert call_kwargs[0][0] == "llm.fallback"
