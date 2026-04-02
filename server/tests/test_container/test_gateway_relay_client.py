"""Tests for the sandbox gateway relay client."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hive.container.gateway_relay_client import GatewayRelayClient


@pytest.mark.asyncio
async def test_gateway_relay_client_issues_token():
    response = MagicMock()
    response.raise_for_status.return_value = None
    response.json.return_value = {"token": "abc"}
    client = AsyncMock()
    client.post = AsyncMock(return_value=response)
    client.__aenter__.return_value = client
    client.__aexit__.return_value = None

    relay_client = GatewayRelayClient(gateway_url="http://gateway", internal_secret="secret")

    with patch("hive.container.gateway_relay_client.httpx.AsyncClient", return_value=client):
        payload = await relay_client.issue_task_token({"task_id": "task_1"})

    assert payload["token"] == "abc"
    client.post.assert_awaited_once()


@pytest.mark.asyncio
async def test_gateway_relay_client_chats_with_bearer_token():
    response = MagicMock()
    response.raise_for_status.return_value = None
    response.json.return_value = {"text": "relay reply"}
    client = AsyncMock()
    client.post = AsyncMock(return_value=response)
    client.__aenter__.return_value = client
    client.__aexit__.return_value = None

    relay_client = GatewayRelayClient(gateway_url="http://gateway", internal_secret="secret")

    with patch("hive.container.gateway_relay_client.httpx.AsyncClient", return_value=client):
        payload = await relay_client.chat(token="task-token", payload={"model": "qwen3-max", "messages": []})

    assert payload["text"] == "relay reply"
    headers = client.post.await_args.kwargs["headers"]
    assert headers["Authorization"] == "Bearer task-token"
