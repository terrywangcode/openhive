"""Tests for the shared gateway-issued task relay client."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from hive.agent.providers.base import LLMResponse
from hive.container.task_relay_client import GatewayTaskRelayHTTPClient


def _build_client(
    *, gateway_client: MagicMock | None = None, backend: str = "agent-runtime"
) -> GatewayTaskRelayHTTPClient:
    relay_gateway_client = gateway_client
    if relay_gateway_client is None:
        relay_gateway_client = MagicMock()
        relay_gateway_client.issue_task_token = AsyncMock(
            return_value={"token": "issued-token", "expires_at": "2099-01-01T00:00:00"}
        )
        relay_gateway_client.chat = AsyncMock(
            return_value={
                "text": "relay reply",
                "tool_calls": [],
                "usage": {"input_tokens": 3, "output_tokens": 5},
                "stop_reason": "stop",
                "raw": {"source": "gateway"},
            }
        )
    return GatewayTaskRelayHTTPClient(
        gateway_client=relay_gateway_client,
        task_id="keeper:test",
        project_id="proj_test",
        backend=backend,
        allowed_models=["qwen3-max", "gpt-4.1-mini", "qwen3-max"],
        max_requests=17,
        max_input_tokens=1234,
        max_output_tokens=567,
        expires_in_seconds=321,
    )


@pytest.mark.asyncio
async def test_task_relay_client_issues_token_with_backend_and_budgets() -> None:
    gateway_client = MagicMock()
    gateway_client.issue_task_token = AsyncMock(
        return_value={"token": "issued-token", "expires_at": "2099-01-01T00:00:00"}
    )
    gateway_client.chat = AsyncMock(
        return_value={
            "text": "relay reply",
            "tool_calls": [],
            "usage": {"input_tokens": 1, "output_tokens": 2},
            "stop_reason": "stop",
            "raw": {},
        }
    )
    client = _build_client(gateway_client=gateway_client, backend="sandbox-relay")

    await client.chat(model="qwen3-max", messages=[{"role": "user", "content": "hello"}], max_tokens=32)

    payload = gateway_client.issue_task_token.await_args.args[0]
    assert payload == {
        "task_id": "keeper:test",
        "project_id": "proj_test",
        "backend": "sandbox-relay",
        "allowed_models": ["qwen3-max", "gpt-4.1-mini"],
        "max_requests": 17,
        "max_input_tokens": 1234,
        "max_output_tokens": 567,
        "expires_in_seconds": 321,
    }


@pytest.mark.asyncio
async def test_task_relay_client_rejects_disallowed_model_before_gateway_call() -> None:
    gateway_client = MagicMock()
    gateway_client.issue_task_token = AsyncMock()
    gateway_client.chat = AsyncMock()
    client = _build_client(gateway_client=gateway_client)

    with pytest.raises(ValueError, match="not allowed"):
        await client.chat(model="claude-sonnet-4-20250514", messages=[], max_tokens=32)

    gateway_client.issue_task_token.assert_not_awaited()
    gateway_client.chat.assert_not_awaited()


@pytest.mark.asyncio
async def test_task_relay_client_refreshes_token_after_401() -> None:
    request = httpx.Request("POST", "http://gateway.test/api/internal/llm-relay/chat")
    gateway_client = MagicMock()
    gateway_client.issue_task_token = AsyncMock(
        side_effect=[
            {"token": "stale-token", "expires_at": "2099-01-01T00:00:00"},
            {"token": "fresh-token", "expires_at": "2099-01-01T00:00:00"},
        ]
    )
    gateway_client.chat = AsyncMock(
        side_effect=[
            httpx.HTTPStatusError(
                "expired",
                request=request,
                response=httpx.Response(401, request=request),
            ),
            {
                "text": "relay reply",
                "tool_calls": [],
                "usage": {"input_tokens": 3, "output_tokens": 5},
                "stop_reason": "stop",
                "raw": {"source": "gateway"},
            },
        ]
    )
    client = _build_client(gateway_client=gateway_client)

    response = await client.chat(model="qwen3-max", messages=[{"role": "user", "content": "hello"}], max_tokens=32)

    assert response.text == "relay reply"
    assert gateway_client.issue_task_token.await_count == 2
    assert gateway_client.chat.await_count == 2
    first_call = gateway_client.chat.await_args_list[0].kwargs
    second_call = gateway_client.chat.await_args_list[1].kwargs
    assert first_call["token"] == "stale-token"
    assert second_call["token"] == "fresh-token"


@pytest.mark.asyncio
async def test_task_relay_client_deserializes_llm_response_shape() -> None:
    gateway_client = MagicMock()
    gateway_client.issue_task_token = AsyncMock(
        return_value={"token": "issued-token", "expires_at": "2099-01-01T00:00:00"}
    )
    gateway_client.chat = AsyncMock(
        return_value={
            "text": "tool response",
            "tool_calls": [{"id": "call_1", "name": "search", "arguments": {"query": "docs"}}],
            "usage": {
                "input_tokens": 11,
                "output_tokens": 7,
                "cache_read_tokens": 2,
                "cache_write_tokens": 1,
            },
            "stop_reason": "tool_calls",
            "raw": {"provider": "mock"},
        }
    )
    client = _build_client(gateway_client=gateway_client)

    response = await client.chat(model="qwen3-max", messages=[{"role": "user", "content": "hello"}], max_tokens=32)

    assert isinstance(response, LLMResponse)
    assert response.text == "tool response"
    assert response.stop_reason == "tool_calls"
    assert response.tool_calls is not None
    assert response.tool_calls[0].id == "call_1"
    assert response.tool_calls[0].name == "search"
    assert response.tool_calls[0].arguments == {"query": "docs"}
    assert response.usage.input_tokens == 11
    assert response.usage.output_tokens == 7
    assert response.usage.cache_read_tokens == 2
    assert response.usage.cache_write_tokens == 1
    assert response.raw == {"provider": "mock"}
