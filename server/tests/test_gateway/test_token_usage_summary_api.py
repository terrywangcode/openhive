"""Tests for token usage summary endpoints."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from hive.db.queries import TokenUsageScopeRow
from hive.gateway.api.projects import get_current_user, get_db_session, router


def _project(project_id: str = "proj1", pm_user_id: str = "pm_user") -> MagicMock:
    p = MagicMock()
    p.id = project_id
    p.pm_user_id = pm_user_id
    return p


def _app_with_session(session: AsyncMock) -> TestClient:
    app = FastAPI()
    app.include_router(router)

    async def _user():
        return {"user_id": "pm_user", "role": "admin"}

    async def _session():
        yield session

    app.dependency_overrides[get_current_user] = _user
    app.dependency_overrides[get_db_session] = _session
    return TestClient(app)


def test_agent_token_usage_summary_endpoint_returns_rows():
    session = AsyncMock()
    session.get = AsyncMock(return_value=_project())
    client = _app_with_session(session)
    rows = [
        TokenUsageScopeRow(
            scope_id="keeper:proj1",
            model="claude-sonnet-4-6",
            input_tokens=100,
            output_tokens=50,
            cache_read_tokens=0,
            cache_write_tokens=0,
            request_count=2,
            error_count=0,
            estimated_cost_usd=0.00105,
        )
    ]

    with patch("hive.gateway.api.projects.get_agent_token_usage_summary", new=AsyncMock(return_value=rows)):
        resp = client.get("/api/projects/proj1/token-usage/agents")

    assert resp.status_code == 200
    body = resp.json()
    assert body[0]["scope_id"] == "keeper:proj1"
    assert body[0]["request_count"] == 2
    assert body[0]["estimated_cost_usd"] == 0.00105


def test_session_token_usage_summary_endpoint_returns_rows():
    session = AsyncMock()
    session.get = AsyncMock(return_value=_project())
    client = _app_with_session(session)
    rows = [
        TokenUsageScopeRow(
            scope_id="sess_1",
            model="claude-sonnet-4-6",
            input_tokens=120,
            output_tokens=60,
            cache_read_tokens=0,
            cache_write_tokens=0,
            request_count=2,
            error_count=0,
            estimated_cost_usd=0.00126,
        )
    ]

    with patch("hive.gateway.api.projects.get_session_token_usage_summary", new=AsyncMock(return_value=rows)):
        resp = client.get("/api/projects/proj1/token-usage/sessions")

    assert resp.status_code == 200
    body = resp.json()
    assert body[0]["scope_id"] == "sess_1"
    assert body[0]["output_tokens"] == 60
    assert body[0]["estimated_cost_usd"] == 0.00126
