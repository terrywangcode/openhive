"""L4 — Sandbox container entrypoint integration tests.

Tests the sandbox API (create_app from sandbox_api.py) via FastAPI TestClient:
- healthz reports role="sandbox"
- Routes include /commands/ and /dev-tasks/
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

from fastapi.testclient import TestClient

from hive.container.sandbox_api import create_app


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
