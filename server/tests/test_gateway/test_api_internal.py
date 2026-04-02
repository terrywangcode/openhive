"""Tests for internal gateway dev-task relay endpoints."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from hive.gateway.api.internal import (
    get_internal_secret,
    get_relay_service,
    get_token_service,
    router,
)
from hive.gateway.dev_task_relay import DevTaskTokenService


def _client(token_service=None, relay_service=None) -> TestClient:
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_internal_secret] = lambda: "internal-secret"
    app.dependency_overrides[get_token_service] = lambda: token_service or DevTaskTokenService("internal-secret")
    app.dependency_overrides[get_relay_service] = lambda: relay_service or AsyncMock()
    return TestClient(app)


def test_issue_dev_task_token_requires_internal_secret():
    client = _client()

    resp = client.post(
        "/api/internal/dev-task-tokens",
        json={
            "task_id": "task_1",
            "project_id": "proj_1",
            "backend": "codex",
            "allowed_models": ["qwen3-max"],
        },
    )

    assert resp.status_code == 401


def test_issue_dev_task_token_returns_signed_token():
    token_service = DevTaskTokenService("internal-secret")
    client = _client(token_service=token_service)

    resp = client.post(
        "/api/internal/dev-task-tokens",
        headers={"X-Internal-Secret": "internal-secret"},
        json={
            "task_id": "task_1",
            "project_id": "proj_1",
            "backend": "codex",
            "allowed_models": ["qwen3-max"],
        },
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["task_id"] == "task_1"
    assert body["project_id"] == "proj_1"
    assert body["token"]


def test_relay_chat_requires_bearer_token():
    client = _client(relay_service=AsyncMock())

    resp = client.post(
        "/api/internal/llm-relay/chat",
        json={"model": "qwen3-max", "messages": [{"role": "user", "content": "hi"}]},
    )

    assert resp.status_code == 401


def test_relay_chat_returns_relay_payload():
    relay_service = AsyncMock()
    relay_service.relay_chat.return_value = (
        MagicMock(task_id="task_1"),
        MagicMock(
            text="relay reply",
            tool_calls=[],
            usage=MagicMock(
                input_tokens=10,
                output_tokens=20,
                cache_read_tokens=0,
                cache_write_tokens=0,
            ),
            stop_reason="stop",
            raw={"id": "resp_1"},
        ),
    )
    client = _client(relay_service=relay_service)

    resp = client.post(
        "/api/internal/llm-relay/chat",
        headers={"Authorization": "Bearer test-token"},
        json={"model": "qwen3-max", "messages": [{"role": "user", "content": "hi"}]},
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["text"] == "relay reply"
    assert body["usage"]["input_tokens"] == 10
