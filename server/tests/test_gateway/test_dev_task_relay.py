"""Tests for gateway dev-task token issuance and relay services."""

from __future__ import annotations

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hive.agent.providers.base import LLMResponse, TokenUsage
from hive.errors import AuthorizationError
from hive.gateway.crypto import encrypt_secret
from hive.gateway.dev_task_relay import DevTaskRelayService, DevTaskTokenService
from hive.tracing import clear_trace_id


def _session_factory(session: AsyncMock | None = None):
    if session is None:
        session = AsyncMock()
    session.add = MagicMock()
    execute_result = MagicMock()
    execute_result.scalar_one_or_none.return_value = None
    session.execute = AsyncMock(return_value=execute_result)
    session.get = AsyncMock(return_value=None)

    @asynccontextmanager
    async def factory():
        yield session

    return factory, session


def test_dev_task_token_roundtrip():
    service = DevTaskTokenService("relay-secret")

    token, claims = service.issue_token(
        task_id="task_1",
        project_id="proj_1",
        backend="codex",
        allowed_models=["qwen3-max"],
        max_requests=5,
        max_input_tokens=1000,
        max_output_tokens=500,
    )

    decoded = service.decode_token(token)
    assert decoded.task_id == claims.task_id
    assert decoded.project_id == claims.project_id
    assert decoded.allowed_models == ["qwen3-max"]


def test_dev_task_token_rejects_expired(monkeypatch):
    service = DevTaskTokenService("relay-secret")
    fake_now = [100.0]
    monkeypatch.setattr("hive.gateway.dev_task_relay.time.time", lambda: fake_now[0])
    token, _ = service.issue_token(
        task_id="task_1",
        project_id="proj_1",
        backend="codex",
        allowed_models=["qwen3-max"],
        max_requests=1,
        max_input_tokens=100,
        max_output_tokens=50,
        expires_in_seconds=1,
    )

    fake_now[0] = 200.0
    with pytest.raises(AuthorizationError, match="expired"):
        service.decode_token(token)


def test_dev_task_token_enforces_budgets():
    service = DevTaskTokenService("relay-secret")
    token, _ = service.issue_token(
        task_id="task_1",
        project_id="proj_1",
        backend="codex",
        allowed_models=["qwen3-max"],
        max_requests=1,
        max_input_tokens=100,
        max_output_tokens=50,
    )

    service.authorize_request(
        token=token,
        model="qwen3-max",
        estimated_input_tokens=10,
        requested_output_tokens=20,
    )
    service.record_usage(token=token, input_tokens=10, output_tokens=20)

    with pytest.raises(AuthorizationError, match="request budget exceeded"):
        service.authorize_request(
            token=token,
            model="qwen3-max",
            estimated_input_tokens=10,
            requested_output_tokens=10,
        )


@pytest.mark.asyncio
async def test_relay_service_validates_and_audits_usage():
    clear_trace_id()
    token_service = DevTaskTokenService("relay-secret")
    token, _ = token_service.issue_token(
        task_id="task_1",
        project_id="proj_1",
        backend="codex",
        allowed_models=["qwen3-max"],
        max_requests=5,
        max_input_tokens=1000,
        max_output_tokens=500,
    )
    fake_provider = MagicMock()
    fake_provider.count_tokens.return_value = 25
    fake_provider.chat = AsyncMock(
        return_value=LLMResponse(
            text="relay reply",
            tool_calls=[],
            usage=TokenUsage(input_tokens=25, output_tokens=40),
            stop_reason="stop",
            raw={"id": "resp_1"},
        )
    )
    credential_proxy = MagicMock()
    credential_proxy.resolve_sync.return_value = "secret-key"
    factory, session = _session_factory()
    relay = DevTaskRelayService(
        token_service,
        credential_proxy,
        session_factory=factory,
        encryption_key=None,
    )

    with patch("hive.gateway.dev_task_relay.create_provider", return_value=fake_provider):
        claims, response = await relay.relay_chat(
            token=token,
            model="qwen3-max",
            messages=[{"role": "user", "content": "hi"}],
            max_tokens=128,
        )

    assert claims.task_id == "task_1"
    assert response.text == "relay reply"
    credential_proxy.resolve_sync.assert_called_once_with("QWEN_API_KEY")
    session.add.assert_called_once()
    session.commit.assert_awaited_once()
    usage_row = session.add.call_args.args[0]
    assert usage_row.trace_id == "task_1"
    assert usage_row.agent_id == "devtask:task_1"
    assert usage_row.project_id == "proj_1"
    assert usage_row.cache_read_tokens == 0
    assert usage_row.cache_write_tokens == 0


@pytest.mark.asyncio
async def test_relay_service_audit_trace_id_fits_db_limit_for_work_run_ids():
    clear_trace_id()
    task_id = "9c1a78eb2f334a2dbf6151919c51b120"
    token_service = DevTaskTokenService("relay-secret")
    token, _ = token_service.issue_token(
        task_id=task_id,
        project_id="proj_1",
        backend="codex",
        allowed_models=["qwen3-max"],
        max_requests=5,
        max_input_tokens=1000,
        max_output_tokens=500,
    )
    fake_provider = MagicMock()
    fake_provider.count_tokens.return_value = 25
    fake_provider.chat = AsyncMock(
        return_value=LLMResponse(
            text="relay reply",
            tool_calls=[],
            usage=TokenUsage(input_tokens=25, output_tokens=40),
            stop_reason="stop",
            raw={"id": "resp_1"},
        )
    )
    credential_proxy = MagicMock()
    credential_proxy.resolve_sync.return_value = "secret-key"
    factory, session = _session_factory()
    relay = DevTaskRelayService(
        token_service,
        credential_proxy,
        session_factory=factory,
        encryption_key=None,
    )

    with patch("hive.gateway.dev_task_relay.create_provider", return_value=fake_provider):
        await relay.relay_chat(
            token=token,
            model="qwen3-max",
            messages=[{"role": "user", "content": "hi"}],
            max_tokens=128,
        )

    usage_row = session.add.call_args.args[0]
    assert usage_row.trace_id == task_id
    assert len(usage_row.trace_id) <= 32
    assert usage_row.agent_id == f"devtask:{task_id}"


@pytest.mark.asyncio
async def test_relay_service_rejects_disallowed_model():
    token_service = DevTaskTokenService("relay-secret")
    token, _ = token_service.issue_token(
        task_id="task_1",
        project_id="proj_1",
        backend="codex",
        allowed_models=["qwen3-max"],
        max_requests=5,
        max_input_tokens=1000,
        max_output_tokens=500,
    )
    relay = DevTaskRelayService(
        token_service,
        MagicMock(),
        session_factory=None,
        encryption_key=None,
    )

    with pytest.raises(AuthorizationError, match="not allowed"):
        await relay.relay_chat(
            token=token,
            model="deepseek-chat",
            messages=[{"role": "user", "content": "hi"}],
            max_tokens=128,
        )


@pytest.mark.asyncio
async def test_relay_service_prefers_gateway_managed_secret_over_env():
    token_service = DevTaskTokenService("relay-secret")
    token, _ = token_service.issue_token(
        task_id="task_1",
        project_id="proj_1",
        backend="codex",
        allowed_models=["qwen3-max"],
        max_requests=5,
        max_input_tokens=1000,
        max_output_tokens=500,
    )
    fake_provider = MagicMock()
    fake_provider.count_tokens.return_value = 25
    fake_provider.chat = AsyncMock(
        return_value=LLMResponse(
            text="relay reply",
            tool_calls=[],
            usage=TokenUsage(input_tokens=25, output_tokens=40),
            stop_reason="stop",
            raw={"id": "resp_1"},
        )
    )
    credential_proxy = MagicMock()
    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    execute_result = MagicMock()
    execute_result.scalar_one_or_none.return_value = None
    session.execute = AsyncMock(return_value=execute_result)
    session.get = AsyncMock(
        return_value=MagicMock(
            provider_id="qwen",
            api_key_secret_enc=encrypt_secret("stored-secret-key", "relay-encryption-key"),
            base_url_override="https://proxy.example/v1",
        )
    )

    @asynccontextmanager
    async def factory():
        yield session

    relay = DevTaskRelayService(
        token_service,
        credential_proxy,
        session_factory=factory,
        encryption_key="relay-encryption-key",
    )

    with patch("hive.gateway.dev_task_relay.create_provider", return_value=fake_provider) as create_provider_mock:
        await relay.relay_chat(
            token=token,
            model="qwen3-max",
            messages=[{"role": "user", "content": "hi"}],
            max_tokens=128,
        )

    credential_proxy.resolve_sync.assert_not_called()
    create_provider_mock.assert_called_once_with(
        "qwen3-max",
        api_key="stored-secret-key",
        base_url_override="https://proxy.example/v1",
    )
