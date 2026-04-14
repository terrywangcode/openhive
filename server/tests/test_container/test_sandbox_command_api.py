"""Tests for the reusable sandbox-local command API."""

from __future__ import annotations

import os
import time
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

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
            "command": ["python3", "--version"],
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
    assert "Python" in logs.json()["stdout"]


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
            "command": ["python3", "-m", "http.server"],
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
            "command": ["python3", "--version"],
            "cwd": str(tmp_path),
        },
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Project scope mismatch"


def test_command_api_rejects_shell_entrypoints(tmp_path: Path):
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
            "command": ["/bin/sh", "-lc", "echo nope"],
            "cwd": str(tmp_path),
        },
    )

    assert response.status_code == 422
    assert "not allowed" in response.json()["detail"]


def test_command_api_rejects_environment_overrides(tmp_path: Path):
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
            "command": ["python3", "--version"],
            "cwd": str(tmp_path),
            "env": {"OPENAI_API_KEY": "sk-test"},
        },
    )

    assert response.status_code == 422
    assert "Environment overrides are not supported" in response.json()["detail"]


def test_command_api_rejects_network_install_without_allowlisted_registry(tmp_path: Path):
    session = AsyncMock()
    client = TestClient(
        create_app(
            session_factory=_async_context_session(session),
            command_service=SandboxLocalCommandService(commands_root=tmp_path / "commands"),
        )
    )

    with patch.dict(os.environ, {"HIVE_SANDBOX_ALLOWLIST_DOMAINS": "registry.npmjs.org"}):
        response = client.post(
            "/commands",
            headers={"X-Project-Id": "proj_1"},
            json={
                "project_id": "proj_1",
                "command": ["npm", "install"],
                "cwd": str(tmp_path),
                "network_mode": "allowlisted",
            },
        )

    assert response.status_code == 422
    assert "explicit allowlisted registry" in response.json()["detail"]


def test_command_api_rejects_vendor_registry_even_when_allowlisted(tmp_path: Path):
    session = AsyncMock()
    client = TestClient(
        create_app(
            session_factory=_async_context_session(session),
            command_service=SandboxLocalCommandService(commands_root=tmp_path / "commands"),
        )
    )

    with patch.dict(
        os.environ,
        {"HIVE_SANDBOX_ALLOWLIST_DOMAINS": "api.openai.com,registry.npmjs.org"},
    ):
        response = client.post(
            "/commands",
            headers={"X-Project-Id": "proj_1"},
            json={
                "project_id": "proj_1",
                "command": ["pip", "install", "--index-url", "https://api.openai.com/v1"],
                "cwd": str(tmp_path),
                "network_mode": "allowlisted",
            },
        )

    assert response.status_code == 422
    assert "gateway relay" in response.json()["detail"]
