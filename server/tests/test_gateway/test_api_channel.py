"""Tests for project channel configuration API endpoints (multi-channel)."""

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from hive.gateway.api.projects import (
    get_current_user,
    get_db_session,
    get_encryption_key,
    get_project_ws_manager,
    router,
)

# cryptography may not be installed in the bare test environment
try:
    from hive.gateway.crypto import encrypt_secret as _enc, decrypt_secret as _dec
    _HAS_CRYPTO = True
except (ImportError, ModuleNotFoundError):
    _HAS_CRYPTO = False

_requires_crypto = pytest.mark.skipif(not _HAS_CRYPTO, reason="cryptography not installed")
_FAKE_ENC = "FAKEENC::"

ENCRYPTION_KEY = "test-encryption-key-for-tests"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_project(project_id: str = "demo", pm_user_id: str = "pm_alice"):
    p = MagicMock()
    p.id = project_id
    p.name = "Demo"
    p.status = "active"
    p.pm_user_id = pm_user_id
    p.config_path = f"projects/{project_id}/config.yaml"
    p.created_at = datetime(2026, 1, 1)
    return p


def _make_channel(
    channel_id: str = "ch_001",
    project_id: str = "demo",
    feishu_app_id: str = "cli_abc123",
    label: str | None = "Default",
):
    ch = MagicMock()
    ch.id = channel_id
    ch.project_id = project_id
    ch.feishu_app_id = feishu_app_id
    ch.feishu_app_secret_enc = "encrypted_token"
    ch.label = label
    return ch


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


def _build_app(role: str = "pm", user_id: str = "pm_alice") -> tuple[FastAPI, AsyncMock]:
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
# GET /api/projects/{id}/channels
# ---------------------------------------------------------------------------

def test_list_channels_empty():
    """Returns empty list when no channels are configured."""
    project = _make_project()
    app, session = _build_app()
    # project lookup then channel list
    session.execute.side_effect = [
        _scalar_result([project]),
        _scalar_result([]),
    ]

    client = TestClient(app)
    resp = client.get("/api/projects/demo/channels")
    assert resp.status_code == 200
    assert resp.json() == []


def test_list_channels_returns_configured_channels():
    """Returns list of channels with app_id and label."""
    project = _make_project()
    channel = _make_channel()
    app, session = _build_app()
    session.execute.side_effect = [
        _scalar_result([project]),
        _scalar_result([channel]),
    ]

    client = TestClient(app)
    resp = client.get("/api/projects/demo/channels")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["feishu_app_id"] == "cli_abc123"
    assert data[0]["channel_id"] == "ch_001"
    assert data[0]["label"] == "Default"


def test_list_channels_access_denied():
    """PM cannot list another PM's channels."""
    project = _make_project(pm_user_id="other_pm")
    app, session = _build_app(user_id="pm_alice", role="pm")
    session.execute.return_value = _scalar_result([project])

    client = TestClient(app)
    resp = client.get("/api/projects/demo/channels")
    assert resp.status_code == 403


def test_list_channels_project_not_found():
    """Returns 404 for non-existent project."""
    app, session = _build_app()
    session.execute.return_value = _scalar_result([])

    client = TestClient(app)
    resp = client.get("/api/projects/nonexistent/channels")
    assert resp.status_code == 404


def test_list_channels_admin_can_access_any():
    """Admin can access any project's channels."""
    project = _make_project(pm_user_id="other_pm")
    app, session = _build_app(user_id="admin", role="admin")
    session.execute.side_effect = [
        _scalar_result([project]),
        _scalar_result([]),
    ]

    client = TestClient(app)
    resp = client.get("/api/projects/demo/channels")
    assert resp.status_code == 200


# ---------------------------------------------------------------------------
# POST /api/projects/{id}/channels
# ---------------------------------------------------------------------------

@_requires_crypto
def test_create_channel_success():
    """Creating a channel encrypts the secret, starts WS, returns ChannelInfo."""
    project = _make_project()
    app, session = _build_app()
    ws_manager = MagicMock()
    app.dependency_overrides[get_project_ws_manager] = lambda: ws_manager

    # project lookup, duplicate guard (no existing)
    session.execute.side_effect = [
        _scalar_result([project]),
        _scalar_result([]),    # no duplicate
    ]
    session.commit = AsyncMock()

    client = TestClient(app)
    resp = client.post(
        "/api/projects/demo/channels",
        json={"feishu_app_id": "cli_new", "app_secret": "secret_value", "label": "采集Bot"},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["feishu_app_id"] == "cli_new"
    assert data["label"] == "采集Bot"
    assert "channel_id" in data

    # WS should be started
    ws_manager.start_channel.assert_called_once()


@_requires_crypto
def test_create_channel_duplicate_rejected():
    """Returns 409 when app_id already exists for this project."""
    project = _make_project()
    existing_channel = _make_channel()
    app, session = _build_app()

    session.execute.side_effect = [
        _scalar_result([project]),
        _scalar_result([existing_channel]),  # duplicate found
    ]

    client = TestClient(app)
    resp = client.post(
        "/api/projects/demo/channels",
        json={"feishu_app_id": "cli_abc123", "app_secret": "secret"},
    )
    assert resp.status_code == 409


def test_create_channel_validates_empty_app_id():
    """Empty feishu_app_id is rejected by Pydantic validation."""
    app, _ = _build_app()

    client = TestClient(app)
    resp = client.post(
        "/api/projects/demo/channels",
        json={"feishu_app_id": "", "app_secret": "secret"},
    )
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# PATCH /api/projects/{id}/channels/{channel_id}
# ---------------------------------------------------------------------------

@_requires_crypto
def test_update_channel_success():
    """Updating a channel re-encrypts the secret and restarts WS."""
    project = _make_project()
    channel = _make_channel()
    app, session = _build_app()
    ws_manager = MagicMock()
    app.dependency_overrides[get_project_ws_manager] = lambda: ws_manager

    session.execute.side_effect = [
        _scalar_result([project]),
        _scalar_result([channel]),
    ]
    session.commit = AsyncMock()

    client = TestClient(app)
    resp = client.patch(
        "/api/projects/demo/channels/ch_001",
        json={"app_secret": "new_secret", "label": "Updated"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["feishu_app_id"] == "cli_abc123"  # unchanged

    # Verify the WS is restarted and mock channel updated
    ws_manager.start_channel.assert_called_once()
    assert channel.feishu_app_secret_enc is not None  # was updated


def test_update_channel_validates_empty_secret():
    """Empty app_secret is rejected by Pydantic validation."""
    app, _ = _build_app()

    client = TestClient(app)
    resp = client.patch(
        "/api/projects/demo/channels/ch_001",
        json={"app_secret": ""},
    )
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# DELETE /api/projects/{id}/channels/{channel_id}
# ---------------------------------------------------------------------------

def test_delete_channel_success():
    """Deleting a channel stops WS and removes the record."""
    project = _make_project()
    channel = _make_channel()
    app, session = _build_app()
    ws_manager = MagicMock()
    app.dependency_overrides[get_project_ws_manager] = lambda: ws_manager

    session.execute.side_effect = [
        _scalar_result([project]),
        _scalar_result([channel]),
    ]
    session.delete = AsyncMock()
    session.commit = AsyncMock()

    client = TestClient(app)
    resp = client.delete("/api/projects/demo/channels/ch_001")
    assert resp.status_code == 204
    ws_manager.stop_channel.assert_called_once_with("ch_001")


def test_delete_channel_not_found():
    """Returns 404 when channel doesn't belong to the project."""
    project = _make_project()
    app, session = _build_app()

    session.execute.side_effect = [
        _scalar_result([project]),
        _scalar_result([]),   # channel not found
    ]

    client = TestClient(app)
    resp = client.delete("/api/projects/demo/channels/nonexistent")
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# POST /api/projects/{id}/channels/test
# ---------------------------------------------------------------------------

def test_test_channel_valid_credentials():
    """Returns valid=True when Feishu credentials are accepted."""
    project = _make_project()
    app, session = _build_app()
    session.execute.return_value = _scalar_result([project])

    client = TestClient(app)
    with pytest.MonkeyPatch().context() as mp:
        mp.setattr(
            "hive.gateway.api.projects._feishu_test",
            lambda app_id, app_secret: True,
        )
        resp = client.post(
            "/api/projects/demo/channels/test",
            json={"app_id": "cli_test", "app_secret": "secret"},
        )

    assert resp.status_code == 200
    data = resp.json()
    assert data["valid"] is True


def test_test_channel_invalid_credentials():
    """Returns valid=False when Feishu rejects the credentials."""
    project = _make_project()
    app, session = _build_app()
    session.execute.return_value = _scalar_result([project])

    client = TestClient(app)
    with pytest.MonkeyPatch().context() as mp:
        mp.setattr(
            "hive.gateway.api.projects._feishu_test",
            lambda app_id, app_secret: False,
        )
        resp = client.post(
            "/api/projects/demo/channels/test",
            json={"app_id": "cli_bad", "app_secret": "wrong"},
        )

    assert resp.status_code == 200
    data = resp.json()
    assert data["valid"] is False
