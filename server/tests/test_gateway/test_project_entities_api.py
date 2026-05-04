"""Tests for project entity registry dashboard API."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from hive.db.models import Project
from hive.governance.project_entities import ProjectEntityRegistryError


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


def test_project_entities_list_returns_entities_with_aliases() -> None:
    client = TestClient(_make_app(), raise_server_exceptions=True)
    fake_registry = MagicMock()
    fake_registry.list_entities = AsyncMock(
        return_value=[
            {
                "id": "ent_1",
                "project_id": "proj1",
                "entity_type": "brand",
                "entity_key": "own",
                "display_name": "Own Brand",
                "attributes": {"tier": "strategic"},
                "status": "active",
            }
        ]
    )
    fake_registry.list_aliases = AsyncMock(
        return_value=[
            {
                "id": 1,
                "project_id": "proj1",
                "entity_id": "ent_1",
                "alias": "Own",
                "locale": "en",
                "source": "fixture",
            }
        ]
    )

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch("hive.gateway.api.projects._build_project_entity_registry", return_value=fake_registry),
    ):
        response = client.get("/api/projects/proj1/entities?entity_type=brand")

    assert response.status_code == 200
    payload = response.json()
    assert payload["total_count"] == 1
    assert payload["items"][0]["entity_id"] == "ent_1"
    assert payload["items"][0]["aliases"][0]["alias"] == "Own"
    fake_registry.list_entities.assert_awaited_once_with(entity_type="brand")


def test_create_project_entity_returns_record_and_audits() -> None:
    app = _make_app()
    client = TestClient(app, raise_server_exceptions=True)
    fake_registry = MagicMock()
    fake_registry.create_entity = AsyncMock(
        return_value={
            "id": "ent_1",
            "project_id": "proj1",
            "entity_type": "brand",
            "entity_key": "own",
            "display_name": "Own Brand",
            "attributes": {"tier": "strategic"},
            "status": "active",
        }
    )
    fake_registry.list_aliases = AsyncMock(return_value=[])

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch("hive.gateway.api.projects._build_project_entity_registry", return_value=fake_registry),
    ):
        response = client.post(
            "/api/projects/proj1/entities",
            json={
                "entity_type": "brand",
                "entity_key": "own",
                "display_name": "Own Brand",
                "attributes": {"tier": "strategic"},
            },
        )

    assert response.status_code == 201
    assert response.json()["entity_id"] == "ent_1"
    assert app.state.session.add.called
    assert app.state.session.commit.await_count == 1
    request = fake_registry.create_entity.call_args.args[0]
    assert request.entity_type == "brand"
    assert request.entity_key == "own"


def test_create_project_entity_rejects_secret_like_attributes() -> None:
    client = TestClient(_make_app(), raise_server_exceptions=True)
    fake_registry = MagicMock()
    fake_registry.create_entity = AsyncMock(
        side_effect=ProjectEntityRegistryError(
            "attributes.api_key must use opaque handles instead of raw secret fields."
        )
    )

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch("hive.gateway.api.projects._build_project_entity_registry", return_value=fake_registry),
    ):
        response = client.post(
            "/api/projects/proj1/entities",
            json={
                "entity_type": "source",
                "entity_key": "private-feed",
                "display_name": "Private Feed",
                "attributes": {"api_key": "do-not-store"},
            },
        )

    assert response.status_code == 400
    assert "raw secret" in response.json()["detail"]


def test_create_project_entity_alias_returns_alias_record() -> None:
    app = _make_app()
    client = TestClient(app, raise_server_exceptions=True)
    fake_registry = MagicMock()
    fake_registry.add_alias = AsyncMock(
        return_value={
            "id": 1,
            "project_id": "proj1",
            "entity_id": "ent_1",
            "alias": "Own",
            "locale": "en",
            "source": "fixture",
        }
    )

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch("hive.gateway.api.projects._build_project_entity_registry", return_value=fake_registry),
    ):
        response = client.post(
            "/api/projects/proj1/entities/ent_1/aliases",
            json={"alias": "Own", "locale": "en", "source": "fixture"},
        )

    assert response.status_code == 201
    assert response.json()["alias_id"] == "1"
    assert app.state.session.add.called
    assert app.state.session.commit.await_count == 1
    request = fake_registry.add_alias.call_args.args[0]
    assert request.entity_id == "ent_1"
    assert request.alias == "Own"
