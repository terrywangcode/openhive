"""Tests for the agent container entrypoint."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

from fastapi.testclient import TestClient

from hive.container.agent_entrypoint import create_app
from hive.governance.approval_results import ToolApprovalStatus


def _resume_payload() -> dict[str, object]:
    return {
        "request": {
            "run_id": "run-123",
            "approval_request_id": "approval-123",
            "tool_use_id": "toolu-123",
            "approval_result": {
                "tool_use_id": "toolu-123",
                "approval_request_id": "approval-123",
                "status": "rejected",
                "model_visible_message": "The operator rejected this tool call.",
                "reason": "Needs a safer plan.",
            },
            "actor_id": "pm-1",
            "audit_reason": "Needs a safer plan.",
        },
        "session_id": "sess-1",
    }


def test_healthz_reports_health_only_baseline_by_default() -> None:
    client = TestClient(create_app())

    response = client.get("/healthz")

    assert response.status_code == 200
    body = response.json()
    assert body["runtime_ready"] is False
    assert body["status"] == "ready"
    assert body["readiness_reason"] == "health_only_baseline"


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


def test_resume_run_endpoint_executes_injected_agent_resume() -> None:
    runtime = MagicMock()
    runtime.resume_from_run_state = AsyncMock(return_value="resumed")
    runtime.memory = MagicMock()
    runtime.memory.save_on_release = AsyncMock()
    client = TestClient(create_app(agent_runtime=runtime))

    response = client.post("/resume-run", json=_resume_payload())

    assert response.status_code == 200
    assert response.json() == {"reply": "resumed"}
    runtime.resume_from_run_state.assert_awaited_once()
    resume_request = runtime.resume_from_run_state.await_args.args[0]
    assert resume_request.run_id == "run-123"
    assert resume_request.approval_result.status is ToolApprovalStatus.REJECTED
    assert runtime.resume_from_run_state.await_args.kwargs == {"session_id": "sess-1", "delegation": None}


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
