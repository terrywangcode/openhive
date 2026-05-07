"""Tests for project operational action pack lifecycle API."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from hive.db.models import Project


def _make_app() -> FastAPI:
    from hive.gateway.api.projects import get_current_user, get_db_session, router

    app = FastAPI()
    app.include_router(router)
    session = AsyncMock()
    session.add = MagicMock()
    app.state.session = session

    async def _user():
        return {"user_id": "admin@example.com", "role": "admin"}

    async def _session():
        yield session

    app.dependency_overrides[get_current_user] = _user
    app.dependency_overrides[get_db_session] = _session
    return app


def _project(project_id: str = "proj1") -> MagicMock:
    project = MagicMock(spec=Project)
    project.id = project_id
    project.name = "Project One"
    project.pm_user_id = "admin@example.com"
    project.status = "active"
    return project


def _pack_installation_row(*, enabled: bool = True) -> dict[str, object]:
    return {
        "id": "op_pack_1",
        "project_id": "proj1",
        "pack_id": "customer_signal_triage",
        "display_name": "Customer Signal Triage",
        "version": "1.0.0",
        "source": "builtin",
        "config": {"threshold": "safe"},
        "installed_by": "admin@example.com",
        "installed_at": datetime(2026, 5, 7, 9, 0, tzinfo=UTC),
        "enabled": enabled,
        "created_at": datetime(2026, 5, 7, 9, 1, tzinfo=UTC),
        "updated_at": datetime(2026, 5, 7, 9, 2, tzinfo=UTC),
    }


def test_install_project_operational_action_pack_returns_record() -> None:
    app = _make_app()
    client = TestClient(app, raise_server_exceptions=True)
    fake_store = MagicMock()
    fake_store.install_pack = AsyncMock(return_value=_pack_installation_row())

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch("hive.gateway.api.projects._build_operational_pack_installation_store", return_value=fake_store),
    ):
        response = client.post(
            "/api/projects/proj1/operational-action-packs/installations",
            json={"pack_id": "customer_signal_triage", "config": {"threshold": "safe"}},
        )

    assert response.status_code == 201
    payload = response.json()
    assert payload["pack_id"] == "customer_signal_triage"
    assert payload["installed_by"] == "admin@example.com"
    assert app.state.session.commit.await_count == 1
    request = fake_store.install_pack.call_args.args[0]
    assert request.pack_id == "customer_signal_triage"
    assert request.installed_by == "admin@example.com"


def test_update_project_operational_action_pack_installation_returns_record() -> None:
    app = _make_app()
    client = TestClient(app, raise_server_exceptions=True)
    fake_store = MagicMock()
    fake_store.update_pack = AsyncMock(return_value=_pack_installation_row(enabled=False))

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch("hive.gateway.api.projects._build_operational_pack_installation_store", return_value=fake_store),
    ):
        response = client.patch(
            "/api/projects/proj1/operational-action-packs/installations/customer_signal_triage",
            json={"enabled": False},
        )

    assert response.status_code == 200
    assert response.json()["enabled"] is False
    assert app.state.session.commit.await_count == 1
    assert fake_store.update_pack.call_args.args[0] == "customer_signal_triage"
    request = fake_store.update_pack.call_args.args[1]
    assert request.enabled is False
