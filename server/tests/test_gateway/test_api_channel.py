"""Tests for project channel configuration API endpoints."""

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from hive.gateway.api.projects import (
    get_current_user,
    get_db_session,
    get_encryption_key,
    get_project_ws_manager,
    router,
)

ENCRYPTION_KEY = "test-encryption-key-for-tests"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_project(
    project_id: str = "demo",
    pm_user_id: str = "pm_alice",
    feishu_app_id: str | None = None,
    feishu_app_secret_enc: str | None = None,
):
    p = MagicMock()
    p.id = project_id
    p.name = "Demo"
    p.status = "active"
    p.pm_user_id = pm_user_id
    p.config_path = f"projects/{project_id}/config.yaml"
    p.feishu_app_id = feishu_app_id
    p.feishu_app_secret_enc = feishu_app_secret_enc
    p.created_at = datetime(2026, 1, 1)
    return p


def _scalar_result(items: list):
    result = MagicMock()
    scalars = MagicMock()
    scalars.all.return_value = items
    scalars.first.return_value = items[0] if items else None
    result.scalars.return_value = scalars
    return result


def _async_gen(session):
    async def dep():
        yield session
    return dep


def _build_app(
    role: str = "pm",
    user_id: str = "pm_alice",
) -> tuple[FastAPI, AsyncMock]:
    app = FastAPI()
    app.include_router(router)
    session = AsyncMock()
    user = {"user_id": user_id, "role": role}
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_encryption_key] = lambda: ENCRYPTION_KEY
    ws_manager = MagicMock()
    app.dependency_overrides[get_project_ws_manager] = lambda: ws_manager
    return app, session


# ---------------------------------------------------------------------------
# GET /api/projects/{id}/channel
# ---------------------------------------------------------------------------

def test_get_channel_not_configured():
    """Returns configured=False when no credentials are set."""
    project = _make_project()
    app, session = _build_app()
    session.execute.return_value = _scalar_result([project])

    client = TestClient(app)
    resp = client.get("/api/projects/demo/channel")
    assert resp.status_code == 200
    data = resp.json()
    assert data["configured"] is False
    assert data["app_id"] is None


def test_get_channel_configured():
    """Returns configured=True and app_id when credentials are set."""
    project = _make_project(feishu_app_id="cli_abc123", feishu_app_secret_enc="encrypted_token")
    app, session = _build_app()
    session.execute.return_value = _scalar_result([project])

    client = TestClient(app)
    resp = client.get("/api/projects/demo/channel")
    assert resp.status_code == 200
    data = resp.json()
    assert data["configured"] is True
    assert data["app_id"] == "cli_abc123"


def test_get_channel_project_not_found():
    """Returns 404 for non-existent project."""
    app, session = _build_app()
    session.execute.return_value = _scalar_result([])

    client = TestClient(app)
    resp = client.get("/api/projects/nonexistent/channel")
    assert resp.status_code == 404


def test_get_channel_access_denied():
    """PM cannot access another PM's project channel."""
    project = _make_project(pm_user_id="other_pm")
    app, session = _build_app(user_id="pm_alice", role="pm")
    session.execute.return_value = _scalar_result([project])

    client = TestClient(app)
    resp = client.get("/api/projects/demo/channel")
    assert resp.status_code == 403


def test_get_channel_admin_can_access_any():
    """Admin can access any project's channel config."""
    project = _make_project(pm_user_id="other_pm")
    app, session = _build_app(user_id="admin", role="admin")
    session.execute.return_value = _scalar_result([project])

    client = TestClient(app)
    resp = client.get("/api/projects/demo/channel")
    assert resp.status_code == 200


# ---------------------------------------------------------------------------
# PATCH /api/projects/{id}/channel
# ---------------------------------------------------------------------------

def test_update_channel_success():
    """Saving credentials encrypts the secret and sets configured=True."""
    project = _make_project()
    app, session = _build_app()
    session.execute.return_value = _scalar_result([project])
    session.commit = AsyncMock()

    client = TestClient(app)
    resp = client.patch(
        "/api/projects/demo/channel",
        json={"app_id": "cli_new", "app_secret": "secret_value"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["configured"] is True
    assert data["app_id"] == "cli_new"

    # Verify the mock was updated with encrypted values
    assert project.feishu_app_id == "cli_new"
    assert project.feishu_app_secret_enc is not None
    assert project.feishu_app_secret_enc != "secret_value"  # must be encrypted

    # Verify we can decrypt it back
    from hive.gateway.crypto import decrypt_secret

    assert decrypt_secret(project.feishu_app_secret_enc, ENCRYPTION_KEY) == "secret_value"


def test_update_channel_project_not_found():
    """Returns 404 when project doesn't exist."""
    app, session = _build_app()
    session.execute.return_value = _scalar_result([])

    client = TestClient(app)
    resp = client.patch(
        "/api/projects/nonexistent/channel",
        json={"app_id": "cli_new", "app_secret": "secret"},
    )
    assert resp.status_code == 404


def test_update_channel_validates_empty_app_id():
    """Empty app_id is rejected by Pydantic validation."""
    app, session = _build_app()

    client = TestClient(app)
    resp = client.patch(
        "/api/projects/demo/channel",
        json={"app_id": "", "app_secret": "secret"},
    )
    assert resp.status_code == 422
