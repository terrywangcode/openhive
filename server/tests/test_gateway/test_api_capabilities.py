from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from hive.gateway.api.capabilities import (
    get_current_user,
    get_db_session,
    router,
)


def _scalar_result(item):
    result = MagicMock()
    scalars = MagicMock()
    scalars.first.return_value = item
    result.scalars.return_value = scalars
    return result


def _async_gen(session):
    async def dep():
        yield session

    return dep


def _build_project(*, pm_user_id: str = "ou_admin"):
    project = MagicMock()
    project.id = "proj-001"
    project.pm_user_id = pm_user_id
    return project


def _build_agent(*, project_id: str = "proj-001", agent_id: str = "keeper:proj-001"):
    agent = MagicMock()
    agent.id = agent_id
    agent.project_id = project_id
    return agent


def _build_app(
    *,
    authenticated: bool = True,
    user_role: str = "admin",
    user_id: str = "ou_admin",
) -> tuple[FastAPI, AsyncMock]:
    app = FastAPI()
    app.include_router(router)
    session = AsyncMock()
    session.add = MagicMock()

    if authenticated:
        app.dependency_overrides[get_current_user] = lambda: {"user_id": user_id, "role": user_role}
    else:
        async def _reject() -> dict:
            raise HTTPException(status_code=401, detail="Not authenticated")

        app.dependency_overrides[get_current_user] = _reject

    app.dependency_overrides[get_db_session] = _async_gen(session)
    return app, session


def test_list_capability_bundles_requires_authentication() -> None:
    app, _session = _build_app(authenticated=False)

    client = TestClient(app)
    response = client.get("/api/capabilities/bundles")

    assert response.status_code == 401


def test_list_capability_bundles_returns_builtin_specs() -> None:
    app, _session = _build_app()

    client = TestClient(app)
    response = client.get("/api/capabilities/bundles")

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] >= 3
    assert any(item["bundle_id"] == "bundle.trend_monitor" for item in payload["items"])


def test_assign_capability_bundle_to_project() -> None:
    app, session = _build_app()
    session.get.side_effect = lambda model, row_id: _build_project() if row_id == "proj-001" else None
    session.execute.return_value = _scalar_result(None)

    client = TestClient(app)
    response = client.post(
        "/api/capabilities/bundles/assign",
        json={
            "project_id": "proj-001",
            "bundle_id": "bundle.trend_monitor",
            "assignment_type": "project",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["project_id"] == "proj-001"
    assert payload["bundle_id"] == "bundle.trend_monitor"
    assert payload["assignment_type"] == "project"
    assert payload["agent_id"] is None
    assert "project.scout.manage" in payload["capability_ids"]
    session.add.assert_called_once()
    session.commit.assert_awaited_once()


def test_assign_capability_bundle_to_agent() -> None:
    app, session = _build_app()

    def _get(model, row_id):
        if row_id == "proj-001":
            return _build_project()
        if row_id == "keeper:proj-001":
            return _build_agent()
        return None

    session.get.side_effect = _get
    session.execute.return_value = _scalar_result(None)

    client = TestClient(app)
    response = client.post(
        "/api/capabilities/bundles/assign",
        json={
            "project_id": "proj-001",
            "bundle_id": "bundle.prompt.eval",
            "assignment_type": "agent",
            "agent_id": "keeper:proj-001",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["assignment_type"] == "agent"
    assert payload["agent_id"] == "keeper:proj-001"
    assert "workspace.file.write" in payload["capability_ids"]


def test_assign_capability_bundle_rejects_pm_without_project_access() -> None:
    app, session = _build_app(user_role="pm", user_id="ou_other")
    session.get.side_effect = (
        lambda model, row_id: _build_project(pm_user_id="ou_owner")
        if row_id == "proj-001"
        else None
    )

    client = TestClient(app)
    response = client.post(
        "/api/capabilities/bundles/assign",
        json={
            "project_id": "proj-001",
            "bundle_id": "bundle.trend_monitor",
            "assignment_type": "project",
        },
    )

    assert response.status_code == 403


def test_assign_capability_bundle_rejects_unknown_bundle() -> None:
    app, session = _build_app()
    session.get.side_effect = lambda model, row_id: _build_project() if row_id == "proj-001" else None

    client = TestClient(app)
    response = client.post(
        "/api/capabilities/bundles/assign",
        json={
            "project_id": "proj-001",
            "bundle_id": "bundle.missing",
            "assignment_type": "project",
        },
    )

    assert response.status_code == 404
