"""Tests for the agent container entrypoint."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

from fastapi.testclient import TestClient

from hive.container.agent_entrypoint import create_app


def test_healthz_reports_runtime_not_ready_by_default() -> None:
    client = TestClient(create_app())

    response = client.get("/healthz")

    assert response.status_code == 503
    body = response.json()
    assert body["runtime_ready"] is False
    assert body["status"] == "starting"
    assert body["readiness_reason"] == "agent_runtime_not_initialized"


def test_run_endpoint_executes_injected_agent() -> None:
    runtime = MagicMock()
    runtime.run = AsyncMock(return_value="hello back")
    runtime.memory = MagicMock()
    runtime.memory.save_on_release = AsyncMock()
    client = TestClient(create_app(agent_runtime=runtime))

    response = client.post(
        "/run",
        json={"input_msg": "hello", "sender": "Alice", "session_id": "sess-1"},
    )

    assert response.status_code == 200
    assert response.json() == {"reply": "hello back"}
    runtime.run.assert_awaited_once_with("hello", sender="Alice", session_id="sess-1", delegation=None)


def test_flush_memory_calls_remote_release_hook() -> None:
    runtime = MagicMock()
    runtime.run = AsyncMock(return_value="hello back")
    runtime.memory = MagicMock()
    runtime.memory.save_on_release = AsyncMock()
    client = TestClient(create_app(agent_runtime=runtime))

    response = client.post("/flush-memory")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    runtime.memory.save_on_release.assert_awaited_once_with()
