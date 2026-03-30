"""Tests for GET /api/projects/{id}/token-usage endpoint (#54)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from hive.db.models import Project
from hive.db.queries import TokenUsageDayRow


def _make_app():
    """Create a minimal FastAPI app with the projects router and stub dependencies."""
    from fastapi import FastAPI

    from hive.gateway.api.projects import (
        get_current_user,
        get_pool,
        get_workspace,
        router,
    )

    app = FastAPI()
    app.include_router(router)

    # Stub auth: admin user that owns project "proj1"
    async def _user():
        return {"user_id": "pm_user", "role": "admin"}

    app.dependency_overrides[get_current_user] = _user
    app.dependency_overrides[get_pool] = lambda: MagicMock()
    app.dependency_overrides[get_workspace] = lambda: MagicMock()

    return app


@pytest.fixture
def client_and_session():
    app = _make_app()
    from hive.gateway.api.projects import get_db_session

    session = AsyncMock()

    async def _session():
        yield session

    app.dependency_overrides[get_db_session] = _session
    client = TestClient(app, raise_server_exceptions=True)
    return client, session


def _project(project_id: str = "proj1", pm_user_id: str = "pm_user") -> MagicMock:
    p = MagicMock(spec=Project)
    p.id = project_id
    p.pm_user_id = pm_user_id
    p.status = "active"
    return p


def test_token_usage_returns_rows(client_and_session):
    client, session = client_and_session
    session.get = AsyncMock(return_value=_project())

    rows = [
        TokenUsageDayRow(date="2026-05-26", model="claude-sonnet-4-6", input_tokens=100, output_tokens=50),
        TokenUsageDayRow(date="2026-05-27", model="claude-sonnet-4-6", input_tokens=120, output_tokens=60),
    ]

    with patch("hive.gateway.api.projects.get_token_usage", new=AsyncMock(return_value=rows)):
        resp = client.get("/api/projects/proj1/token-usage")

    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 2
    assert data[0]["date"] == "2026-05-26"
    assert data[0]["input_tokens"] == 100
    assert data[1]["output_tokens"] == 60


def test_token_usage_empty_project(client_and_session):
    client, session = client_and_session
    session.get = AsyncMock(return_value=_project())

    with patch("hive.gateway.api.projects.get_token_usage", new=AsyncMock(return_value=[])):
        resp = client.get("/api/projects/proj1/token-usage")

    assert resp.status_code == 200
    assert resp.json() == []


def test_token_usage_project_not_found(client_and_session):
    client, session = client_and_session
    session.get = AsyncMock(return_value=None)

    resp = client.get("/api/projects/no-such/token-usage")
    assert resp.status_code == 404


def test_token_usage_days_query_param_passed_through(client_and_session):
    client, session = client_and_session
    session.get = AsyncMock(return_value=_project())

    with patch("hive.gateway.api.projects.get_token_usage", new=AsyncMock(return_value=[])) as mock_fn:
        resp = client.get("/api/projects/proj1/token-usage?days=14")

    assert resp.status_code == 200
    mock_fn.assert_called_once()
    call_kwargs = mock_fn.call_args
    assert call_kwargs.kwargs.get("days") == 14 or call_kwargs.args[2] == 14
