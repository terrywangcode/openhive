"""Tests for GET /api/projects/{id}/traces endpoints (#53)."""

from __future__ import annotations

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from hive.db.models import Project
from hive.db.queries import TraceListRow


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

    async def _user():
        return {"user_id": "pm_user", "role": "admin"}

    app.dependency_overrides[get_current_user] = _user
    app.dependency_overrides[get_pool] = lambda: MagicMock()
    app.dependency_overrides[get_workspace] = lambda: MagicMock()

    return app


def _mock_session_with_project(project: MagicMock | None = None) -> AsyncMock:
    """Return a mock session where execute().scalars().first() returns the project."""
    session = AsyncMock()

    scalars_mock = MagicMock()
    scalars_mock.first.return_value = project

    result_mock = MagicMock()
    result_mock.scalars.return_value = scalars_mock

    session.execute = AsyncMock(return_value=result_mock)
    return session


@pytest.fixture
def client_and_session():
    app = _make_app()
    from hive.gateway.api.projects import get_db_session

    proj = MagicMock(spec=Project)
    proj.id = "proj1"
    proj.pm_user_id = "pm_user"
    proj.status = "active"

    session = _mock_session_with_project(proj)

    async def _session():
        yield session

    app.dependency_overrides[get_db_session] = _session
    client = TestClient(app, raise_server_exceptions=True)
    return client, session


def test_list_traces_returns_items(client_and_session):
    client, session = client_and_session

    rows = [
        TraceListRow(
            trace_id="t1", agent_id="keeper:proj1", operation="agent.run",
            status="ok", duration_ms=500, created_at=datetime(2026, 3, 30),
        ),
    ]

    with patch("hive.gateway.api.projects.list_traces", new=AsyncMock(return_value=rows)):
        resp = client.get("/api/projects/proj1/traces")

    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["trace_id"] == "t1"
    assert data[0]["duration_ms"] == 500


def test_list_traces_empty(client_and_session):
    client, session = client_and_session

    with patch("hive.gateway.api.projects.list_traces", new=AsyncMock(return_value=[])):
        resp = client.get("/api/projects/proj1/traces")

    assert resp.status_code == 200
    assert resp.json() == []


def test_get_trace_detail(client_and_session):
    client, session = client_and_session

    mock_span = MagicMock()
    mock_span.span_id = "s1"
    mock_span.parent_span_id = None
    mock_span.operation = "agent.run"
    mock_span.status = "ok"
    mock_span.start_time = datetime(2026, 3, 30, 12, 0, 0)
    mock_span.duration_ms = 1200
    mock_span.attributes = {"sender": "alice"}

    with patch("hive.gateway.api.projects.get_trace_spans", new=AsyncMock(return_value=[mock_span])):
        resp = client.get("/api/projects/proj1/traces/t1")

    assert resp.status_code == 200
    data = resp.json()
    assert data["trace_id"] == "t1"
    assert data["project_id"] == "proj1"
    assert len(data["spans"]) == 1
    assert data["spans"][0]["operation"] == "agent.run"
    assert data["spans"][0]["duration_ms"] == 1200


def test_get_trace_not_found(client_and_session):
    client, session = client_and_session

    with patch("hive.gateway.api.projects.get_trace_spans", new=AsyncMock(return_value=[])):
        resp = client.get("/api/projects/proj1/traces/nonexistent")

    assert resp.status_code == 404
