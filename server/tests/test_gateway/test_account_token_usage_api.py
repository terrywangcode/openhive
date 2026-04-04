"""Tests for account-scoped token usage endpoints."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from hive.db.queries import TokenUsageDayRow, TokenUsageScopeRow
from hive.gateway.api.projects import get_current_user, get_db_session, router


def _app(current_user: dict, session: AsyncMock) -> TestClient:
    app = FastAPI()
    app.include_router(router)

    async def _user():
        return current_user

    async def _session():
        yield session

    app.dependency_overrides[get_current_user] = _user
    app.dependency_overrides[get_db_session] = _session
    return TestClient(app)


def _project_id_result(ids: list[str]) -> MagicMock:
    result = MagicMock()
    result.all.return_value = [(project_id,) for project_id in ids]
    return result


def test_account_token_usage_returns_daily_rows():
    session = AsyncMock()
    client = _app({"user_id": "pm_user", "role": "pm"}, session)

    rows = [
        TokenUsageDayRow(date="2026-04-01", model="claude-sonnet-4-6", input_tokens=200, output_tokens=100),
    ]

    get_usage = AsyncMock(return_value=rows)
    with patch("hive.gateway.api.projects.get_account_token_usage", new=get_usage):
        resp = client.get("/api/projects/account-token-usage?days=14")

    assert resp.status_code == 200
    body = resp.json()
    assert body[0]["date"] == "2026-04-01"
    assert body[0]["input_tokens"] == 200
    get_usage.assert_awaited_once_with(session, account_ids=["pm_user"], days=14)


def test_account_project_token_usage_returns_scope_rows():
    session = AsyncMock()
    session.execute = AsyncMock(return_value=_project_id_result(["proj1", "proj2"]))
    client = _app({"user_id": "pm_user", "role": "pm"}, session)

    rows = [
        TokenUsageScopeRow(
            scope_id="proj1",
            model="claude-sonnet-4-6",
            input_tokens=120,
            output_tokens=60,
            cache_read_tokens=0,
            cache_write_tokens=0,
            request_count=3,
            error_count=0,
            estimated_cost_usd=0.00126,
        )
    ]

    with patch("hive.gateway.api.projects.get_project_token_usage_summary", new=AsyncMock(return_value=rows)):
        resp = client.get("/api/projects/account-token-usage/projects")

    assert resp.status_code == 200
    body = resp.json()
    assert body[0]["scope_id"] == "proj1"
    assert body[0]["request_count"] == 3
    assert body[0]["estimated_cost_usd"] == 0.00126
