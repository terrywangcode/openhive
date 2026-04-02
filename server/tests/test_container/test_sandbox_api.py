"""Tests for sandbox dev-task API skeleton."""

from __future__ import annotations

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

from hive.container.sandbox_api import create_app


def _async_context_session(session: AsyncMock):
    async def _factory():
        return session

    session.__aenter__ = AsyncMock(return_value=session)
    session.__aexit__ = AsyncMock(return_value=None)
    return MagicMock(return_value=session)


def _task_row(**overrides):
    row = MagicMock()
    row.id = overrides.get("id", "task_1")
    row.project_id = overrides.get("project_id", "proj_1")
    row.requested_by = overrides.get("requested_by", "pm_user")
    row.requested_via_agent_id = overrides.get("requested_via_agent_id", "keeper:proj_1")
    row.backend = overrides.get("backend", "codex")
    row.task_type = overrides.get("task_type", "modify_skill")
    row.status = overrides.get("status", "queued")
    row.network_mode = overrides.get("network_mode", "disabled")
    row.workspace_path = overrides.get("workspace_path")
    row.target_paths = overrides.get("target_paths", ["server/skills/demo"])
    row.prompt = overrides.get("prompt", "Update the skill.")
    row.acceptance_criteria = overrides.get("acceptance_criteria", ["Tests pass"])
    row.result_summary = overrides.get("result_summary")
    row.patch_manifest = overrides.get("patch_manifest")
    row.test_summary = overrides.get("test_summary")
    row.created_at = overrides.get("created_at", datetime(2026, 4, 2, 10, 0, 0))
    row.started_at = overrides.get("started_at")
    row.finished_at = overrides.get("finished_at")
    return row


def _event_row(**overrides):
    row = MagicMock()
    row.id = overrides.get("id", 1)
    row.event_type = overrides.get("event_type", "created")
    row.payload = overrides.get("payload", {"status": "queued"})
    row.created_at = overrides.get("created_at", datetime(2026, 4, 2, 10, 0, 1))
    return row


def _client(session: AsyncMock) -> TestClient:
    return TestClient(create_app(session_factory=_async_context_session(session)))


def test_post_dev_task_creates_task_and_event():
    session = AsyncMock()
    session.commit = AsyncMock()
    task = _task_row()
    event = _event_row()

    with (
        patch("hive.container.sandbox_api.create_dev_task", AsyncMock(return_value=task)) as create_task,
        patch("hive.container.sandbox_api.create_dev_task_event", AsyncMock(return_value=event)) as create_event,
    ):
        client = _client(session)
        resp = client.post(
            "/dev-tasks",
            headers={"X-Project-Id": "proj_1"},
            json={
                "project_id": "proj_1",
                "requested_by": "pm_user",
                "requested_via_agent_id": "keeper:proj_1",
                "backend": "codex",
                "task_type": "modify_skill",
                "network_mode": "disabled",
                "target_paths": ["server/skills/demo"],
                "prompt": "Update the skill.",
                "acceptance_criteria": ["Tests pass"],
            },
        )

    assert resp.status_code == 201
    body = resp.json()
    assert body["id"] == "task_1"
    assert body["status"] == "queued"
    assert body["latest_event"]["event_type"] == "created"
    create_task.assert_awaited_once()
    create_event.assert_awaited_once()
    session.commit.assert_awaited_once()


def test_post_dev_task_rejects_project_scope_mismatch():
    session = AsyncMock()
    session.commit = AsyncMock()
    client = _client(session)

    resp = client.post(
        "/dev-tasks",
        headers={"X-Project-Id": "proj_2"},
        json={
            "project_id": "proj_1",
            "requested_by": "pm_user",
            "requested_via_agent_id": "keeper:proj_1",
            "backend": "codex",
            "task_type": "modify_skill",
            "prompt": "Update the skill.",
        },
    )

    assert resp.status_code == 403
    assert resp.json()["detail"] == "Project scope mismatch"


def test_post_dev_task_validation_failure():
    session = AsyncMock()
    session.commit = AsyncMock()
    client = _client(session)

    resp = client.post(
        "/dev-tasks",
        headers={"X-Project-Id": "proj_1"},
        json={
            "project_id": "proj_1",
            "requested_by": "pm_user",
            "requested_via_agent_id": "keeper:proj_1",
            "backend": "codex",
            "task_type": "modify_skill",
            "prompt": "",
        },
    )

    assert resp.status_code == 422


def test_get_dev_task_returns_task_with_latest_event():
    session = AsyncMock()
    task = _task_row()
    events = [_event_row(id=1, event_type="created"), _event_row(id=2, event_type="queued")]

    with (
        patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=task)),
        patch("hive.container.sandbox_api.list_dev_task_events", AsyncMock(return_value=events)),
    ):
        client = _client(session)
        resp = client.get("/dev-tasks/task_1", headers={"X-Project-Id": "proj_1"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == "task_1"
    assert body["latest_event"]["event_type"] == "queued"


def test_get_dev_task_rejects_cross_project_access():
    session = AsyncMock()

    with patch("hive.container.sandbox_api.get_dev_task", AsyncMock(return_value=None)):
        client = _client(session)
        resp = client.get("/dev-tasks/task_1", headers={"X-Project-Id": "proj_2"})

    assert resp.status_code == 404
    assert resp.json()["detail"] == "Dev task not found"


def test_healthz_reports_sandbox_role():
    session = AsyncMock()
    client = _client(session)

    resp = client.get("/healthz")

    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "role": "sandbox"}
