from __future__ import annotations

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from hive.extensions.catalog import InstalledExtensionRecord, InstallState, MarketplaceSourceType
from hive.gateway.api.capabilities import (
    get_current_user,
    get_db_session,
    get_extension_marketplace_service,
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


class _FakeMarketplaceService:
    def __init__(self, installed_extensions: list[InstalledExtensionRecord] | None = None) -> None:
        self._installed_extensions = tuple(installed_extensions or [])

    def list_installed_extensions(self) -> tuple[InstalledExtensionRecord, ...]:
        return self._installed_extensions


def _build_app(
    *,
    authenticated: bool = True,
    user_role: str = "admin",
    user_id: str = "ou_admin",
    marketplace_service: _FakeMarketplaceService | None = None,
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
    app.dependency_overrides[get_extension_marketplace_service] = lambda: (
        marketplace_service or _FakeMarketplaceService()
    )
    return app, session


def _installed_extension(extension_id: str, *, enabled: bool = True) -> InstalledExtensionRecord:
    return InstalledExtensionRecord(
        extension_id=extension_id,
        version="1.0.0",
        installed_from_source_id="builtin",
        installed_from_source_type=MarketplaceSourceType.BUILT_IN,
        install_state=InstallState.INSTALLED,
        enabled=enabled,
        installed_at=datetime(2026, 4, 11, 10, 0, 0),
        installed_by="ou_admin",
        local_runtime_ref=None,
        error=None,
    )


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
    assert payload["total"] >= 4
    assert any(item["bundle_id"] == "bundle.live.search" for item in payload["items"])
    assert any(item["bundle_id"] == "bundle.excel_analysis" for item in payload["items"])
    assert any(item["bundle_id"] == "bundle.prompt.eval" for item in payload["items"])


def test_assign_excel_capability_bundle_requires_enabled_excel_extension() -> None:
    app, session = _build_app(
        marketplace_service=_FakeMarketplaceService([_installed_extension("bundle.excel.analysis", enabled=True)])
    )
    session.get.side_effect = lambda model, row_id: _build_project() if row_id == "proj-001" else None
    session.execute.return_value = _scalar_result(None)

    client = TestClient(app)
    response = client.post(
        "/api/capabilities/bundles/assign",
        json={
            "project_id": "proj-001",
            "bundle_id": "bundle.excel_analysis",
            "assignment_type": "project",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["bundle_id"] == "bundle.excel_analysis"
    assert "workspace.task.manage" in payload["capability_ids"]


def test_assign_capability_bundle_to_project() -> None:
    app, session = _build_app(
        marketplace_service=_FakeMarketplaceService([_installed_extension("bundle.prompt.eval", enabled=True)])
    )
    session.get.side_effect = lambda model, row_id: _build_project() if row_id == "proj-001" else None
    session.execute.return_value = _scalar_result(None)

    client = TestClient(app)
    response = client.post(
        "/api/capabilities/bundles/assign",
        json={
            "project_id": "proj-001",
            "bundle_id": "bundle.prompt.eval",
            "assignment_type": "project",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["project_id"] == "proj-001"
    assert payload["bundle_id"] == "bundle.prompt.eval"
    assert payload["assignment_type"] == "project"
    assert payload["agent_id"] is None
    assert "workspace.file.write" in payload["capability_ids"]
    session.add.assert_called_once()
    session.commit.assert_awaited_once()


def test_assign_capability_bundle_to_agent() -> None:
    app, session = _build_app(
        marketplace_service=_FakeMarketplaceService([_installed_extension("skill_pack.prompt.eval", enabled=True)])
    )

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
    session.get.side_effect = lambda model, row_id: (
        _build_project(pm_user_id="ou_owner") if row_id == "proj-001" else None
    )

    client = TestClient(app)
    response = client.post(
        "/api/capabilities/bundles/assign",
        json={
            "project_id": "proj-001",
            "bundle_id": "bundle.prompt.eval",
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


def test_assign_capability_bundle_requires_enabled_suggested_extension() -> None:
    app, session = _build_app(marketplace_service=_FakeMarketplaceService([]))
    session.get.side_effect = lambda model, row_id: _build_project() if row_id == "proj-001" else None

    client = TestClient(app)
    response = client.post(
        "/api/capabilities/bundles/assign",
        json={
            "project_id": "proj-001",
            "bundle_id": "bundle.prompt.eval",
            "assignment_type": "project",
        },
    )

    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail["effect"] == "deny"
    assert detail["rule_id"] == "capability_bundle.assignment.missing_enabled_extension"
    assert "bundle.prompt.eval" in detail["reason"]
