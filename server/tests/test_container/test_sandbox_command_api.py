"""Tests for the reusable sandbox-local command API."""

from __future__ import annotations

import time
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

from fastapi.testclient import TestClient

from hive.container.sandbox_api import create_app
from hive.sandbox.local_command_service import SandboxLocalCommandService


def _async_context_session(session: AsyncMock):
    session.__aenter__ = AsyncMock(return_value=session)
    session.__aexit__ = AsyncMock(return_value=None)
    return MagicMock(return_value=session)


def _poll_command(client: TestClient, command_id: str, *, project_id: str) -> dict[str, object]:
    for _ in range(60):
        response = client.get(f"/commands/{command_id}", headers={"X-Project-Id": project_id})
        if response.status_code != 200:
            raise AssertionError(response.text)
        payload = response.json()
        if payload["state"] != "running":
            return payload
        time.sleep(0.05)
    raise AssertionError("Sandbox command API never reached a terminal state.")


def test_command_api_runs_and_returns_logs(tmp_path: Path):
    session = AsyncMock()
    client = TestClient(
        create_app(
            session_factory=_async_context_session(session),
            command_service=SandboxLocalCommandService(commands_root=tmp_path / "commands"),
        )
    )

    response = client.post(
        "/commands",
        headers={"X-Project-Id": "proj_1"},
        json={
            "project_id": "proj_1",
            "command": ["/bin/sh", "-lc", "echo hello"],
            "cwd": str(tmp_path),
        },
    )

    assert response.status_code == 201
    created = response.json()
    command_id = created["command_id"]
    assert created["state"] == "running"

    finished = _poll_command(client, command_id, project_id="proj_1")
    assert finished["state"] == "completed"

    logs = client.get(f"/commands/{command_id}/logs", headers={"X-Project-Id": "proj_1"})
    assert logs.status_code == 200
    assert logs.json()["stdout"].strip() == "hello"


def test_command_api_cancels_running_command(tmp_path: Path):
    session = AsyncMock()
    client = TestClient(
        create_app(
            session_factory=_async_context_session(session),
            command_service=SandboxLocalCommandService(commands_root=tmp_path / "commands"),
        )
    )

    response = client.post(
        "/commands",
        headers={"X-Project-Id": "proj_1"},
        json={
            "project_id": "proj_1",
            "command": ["/bin/sh", "-lc", "sleep 5"],
            "cwd": str(tmp_path),
        },
    )
    assert response.status_code == 201
    command_id = response.json()["command_id"]

    cancelled = client.post(f"/commands/{command_id}/cancel", headers={"X-Project-Id": "proj_1"})
    assert cancelled.status_code == 200
    assert cancelled.json()["state"] == "cancelled"


def test_command_api_rejects_cross_project_scope(tmp_path: Path):
    session = AsyncMock()
    client = TestClient(
        create_app(
            session_factory=_async_context_session(session),
            command_service=SandboxLocalCommandService(commands_root=tmp_path / "commands"),
        )
    )

    response = client.post(
        "/commands",
        headers={"X-Project-Id": "proj_2"},
        json={
            "project_id": "proj_1",
            "command": ["/bin/sh", "-lc", "echo nope"],
            "cwd": str(tmp_path),
        },
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Project scope mismatch"
