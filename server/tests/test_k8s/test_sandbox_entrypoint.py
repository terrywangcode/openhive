"""L4 — Sandbox container entrypoint integration tests.

Tests the sandbox API (create_app from sandbox_api.py) via FastAPI TestClient:
- healthz reports role="sandbox"
- Routes include /commands/ and /dev-tasks/
"""

from __future__ import annotations

from pathlib import Path
from time import sleep
from unittest.mock import AsyncMock, MagicMock

from fastapi.testclient import TestClient

from hive.container.sandbox_api import create_app
from hive.sandbox.local_command_service import SandboxLocalCommandService


def _mock_session_factory():
    """Return a mock session factory suitable for sandbox_api.create_app."""
    session = AsyncMock()
    session.__aenter__ = AsyncMock(return_value=session)
    session.__aexit__ = AsyncMock(return_value=None)
    session.execute = AsyncMock(return_value=MagicMock())
    session.commit = AsyncMock()
    factory = MagicMock(return_value=session)
    return factory


class TestSandboxHealthz:
    """Sandbox container healthz endpoint."""

    def test_healthz_reports_sandbox_role(self):
        app = create_app(session_factory=_mock_session_factory())
        client = TestClient(app)

        response = client.get("/healthz")

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "ok"
        assert body["role"] == "sandbox"


class TestSandboxRoutes:
    """Sandbox API includes expected route prefixes."""

    def test_sandbox_has_command_routes(self):
        app = create_app(session_factory=_mock_session_factory())
        routes = {r.path for r in app.routes}
        # /commands/ router should be included
        assert any("/commands" in r for r in routes), f"No /commands route in {routes}"

    def test_sandbox_has_dev_task_routes(self):
        app = create_app(session_factory=_mock_session_factory())
        routes = {r.path for r in app.routes}
        assert any("/dev-tasks" in r for r in routes), f"No /dev-tasks route in {routes}"

    def test_sandbox_executes_one_real_command_with_tmp_storage(self, tmp_path: Path):
        app = create_app(
            session_factory=_mock_session_factory(),
            command_service=SandboxLocalCommandService(commands_root=tmp_path / "commands"),
        )
        client = TestClient(app)

        created = client.post(
            "/commands",
            headers={"X-Project-Id": "proj_1"},
            json={
                "project_id": "proj_1",
                "command": ["python3", "--version"],
                "cwd": str(tmp_path),
                "network_mode": "disabled",
            },
        )

        assert created.status_code == 201
        payload = created.json()
        command_id = payload["command_id"]

        for _ in range(80):
            fetched = client.get(f"/commands/{command_id}", headers={"X-Project-Id": "proj_1"})
            assert fetched.status_code == 200
            payload = fetched.json()
            if payload["state"] == "completed":
                break
            sleep(0.05)
        else:
            raise AssertionError(f"Sandbox command {command_id} never completed: {payload}")

        assert payload["state"] == "completed"
        logs = client.get(f"/commands/{command_id}/logs", headers={"X-Project-Id": "proj_1"})
        assert logs.status_code == 200
        assert "Python" in logs.json()["stdout"]
