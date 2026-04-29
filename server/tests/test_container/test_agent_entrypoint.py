"""Tests for the agent container entrypoint."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

from fastapi.testclient import TestClient

from hive.agent.run_state import RunResumeStatus
from hive.container.agent_entrypoint import create_app
from hive.governance.approval_results import ToolApprovalStatus
from hive.pool.base import AgentResumeRunResult

AUTH_HEADERS = {"X-Internal-Secret": "runtime-secret"}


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


def test_run_endpoint_requires_auth(monkeypatch) -> None:
    monkeypatch.setenv("HIVE_INTERNAL_SECRET", "runtime-secret")
    runtime = MagicMock()
    runtime.run = AsyncMock(return_value="hello back")
    client = TestClient(create_app(agent_runtime=runtime))

    response = client.post(
        "/run",
        json={"input_msg": "hello", "sender": "Alice", "session_id": "sess-1"},
    )

    assert response.status_code == 401
    runtime.run.assert_not_awaited()


def test_run_endpoint_executes_injected_agent(monkeypatch) -> None:
    monkeypatch.setenv("HIVE_INTERNAL_SECRET", "runtime-secret")
    runtime = MagicMock()
    runtime.run = AsyncMock(return_value="hello back")
    runtime.memory = MagicMock()
    runtime.memory.save_on_release = AsyncMock()
    client = TestClient(create_app(agent_runtime=runtime))

    response = client.post(
        "/run",
        json={"input_msg": "hello", "sender": "Alice", "session_id": "sess-1"},
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 200
    assert response.json() == {"reply": "hello back"}
    runtime.run.assert_awaited_once_with("hello", sender="Alice", session_id="sess-1", delegation=None)


def test_run_endpoint_accepts_resume_request(monkeypatch) -> None:
    monkeypatch.setenv("HIVE_INTERNAL_SECRET", "runtime-secret")
    runtime = MagicMock()
    runtime.resume_from_run_state = AsyncMock(
        return_value=AgentResumeRunResult(status=RunResumeStatus.RESUMED, reply="resumed")
    )
    runtime.memory = MagicMock()
    runtime.memory.save_on_release = AsyncMock()
    client = TestClient(create_app(agent_runtime=runtime))

    payload = {"resume_request": _resume_payload()["request"], "session_id": "sess-1"}
    response = client.post("/run", json=payload, headers=AUTH_HEADERS)

    assert response.status_code == 200
    assert response.json() == {"reply": "resumed", "resume_status": "resumed"}
    runtime.resume_from_run_state.assert_awaited_once()
    resume_request = runtime.resume_from_run_state.await_args.args[0]
    assert resume_request.run_id == "run-123"
    assert resume_request.approval_result.status is ToolApprovalStatus.REJECTED
    assert runtime.resume_from_run_state.await_args.kwargs == {"session_id": "sess-1", "delegation": None}


def test_resume_run_endpoint_executes_injected_agent_resume_as_compat_alias(monkeypatch) -> None:
    monkeypatch.setenv("HIVE_INTERNAL_SECRET", "runtime-secret")
    runtime = MagicMock()
    runtime.resume_from_run_state = AsyncMock(
        return_value=AgentResumeRunResult(status=RunResumeStatus.ALREADY_RECORDED, reply="already done")
    )
    runtime.memory = MagicMock()
    runtime.memory.save_on_release = AsyncMock()
    client = TestClient(create_app(agent_runtime=runtime))

    response = client.post("/resume-run", json=_resume_payload(), headers=AUTH_HEADERS)

    assert response.status_code == 200
    assert response.json() == {"reply": "already done", "resume_status": "already_recorded"}


def test_flush_memory_calls_remote_release_hook(monkeypatch) -> None:
    monkeypatch.setenv("HIVE_INTERNAL_SECRET", "runtime-secret")
    runtime = MagicMock()
    runtime.run = AsyncMock(return_value="hello back")
    runtime.memory = MagicMock()
    runtime.memory.save_on_release = AsyncMock()
    client = TestClient(create_app(agent_runtime=runtime))

    response = client.post("/flush-memory", headers=AUTH_HEADERS)

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    runtime.memory.save_on_release.assert_awaited_once_with()
