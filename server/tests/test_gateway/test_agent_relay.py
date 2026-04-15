"""Tests for the gateway-mediated agent LLM relay path."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hive.agent.providers.base import LLMResponse, TokenUsage
from hive.errors import ConfigError, CredentialUnavailableError
from hive.gateway.crypto import encrypt_secret
from hive.gateway.dev_task_relay import GatewayAgentRelayService


@pytest.mark.asyncio
async def test_agent_relay_uses_gateway_credentials_for_chat():
    proxy = MagicMock()
    proxy.resolve_sync.return_value = "relay-key"
    service = GatewayAgentRelayService(proxy, session_factory=None, encryption_key=None)
    provider = MagicMock()
    provider.chat = AsyncMock(
        return_value=LLMResponse(
            text="relay reply",
            tool_calls=[],
            usage=TokenUsage(input_tokens=12, output_tokens=7),
            stop_reason="stop",
            raw={"id": "relay_resp"},
        )
    )

    with patch("hive.gateway.dev_task_relay.create_provider", return_value=provider) as create_provider_mock:
        response = await service.relay_chat(
            agent_id="keeper:test",
            project_id="test",
            model="qwen3-max",
            messages=[{"role": "user", "content": "hello"}],
            max_tokens=128,
            temperature=0.3,
        )

    assert response.text == "relay reply"
    proxy.resolve_sync.assert_called_once_with("QWEN_API_KEY")
    create_provider_mock.assert_called_once_with(
        "qwen3-max",
        api_key="relay-key",
        base_url_override=None,
    )


@pytest.mark.asyncio
async def test_agent_relay_fails_closed_when_model_credential_is_missing():
    proxy = MagicMock()
    proxy.resolve_sync.side_effect = ConfigError("Missing QWEN_API_KEY")
    service = GatewayAgentRelayService(proxy, session_factory=None, encryption_key=None)

    with pytest.raises(CredentialUnavailableError, match="QWEN_API_KEY"):
        await service.ensure_model_available("qwen3-max")


@pytest.mark.asyncio
async def test_agent_relay_prefers_gateway_managed_provider_secret_over_env():
    proxy = MagicMock()
    session = AsyncMock()
    session.get = AsyncMock(
        return_value=MagicMock(
            provider_id="qwen",
            api_key_secret_enc=encrypt_secret("stored-relay-key", "relay-encryption-key"),
            base_url_override="https://proxy.example/v1",
        )
    )

    class _SessionFactory:
        async def __aenter__(self):
            return session

        async def __aexit__(self, exc_type, exc, tb):
            return False

    def _factory():
        return _SessionFactory()

    service = GatewayAgentRelayService(
        proxy,
        session_factory=_factory,
        encryption_key="relay-encryption-key",
    )
    provider = MagicMock()
    provider.chat = AsyncMock(
        return_value=LLMResponse(
            text="relay reply",
            tool_calls=[],
            usage=TokenUsage(input_tokens=12, output_tokens=7),
            stop_reason="stop",
            raw={"id": "relay_resp"},
        )
    )

    with patch("hive.gateway.dev_task_relay.create_provider", return_value=provider) as create_provider_mock:
        await service.relay_chat(
            agent_id="keeper:test",
            project_id="test",
            model="qwen3-max",
            messages=[{"role": "user", "content": "hello"}],
            max_tokens=128,
            temperature=0.3,
        )

    proxy.resolve_sync.assert_not_called()
    create_provider_mock.assert_called_once_with(
        "qwen3-max",
        api_key="stored-relay-key",
        base_url_override="https://proxy.example/v1",
    )
