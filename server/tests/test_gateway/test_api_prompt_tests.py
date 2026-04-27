"""Tests for prompt shadow testing API endpoints — #16."""

from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from hive.gateway.api.projects import get_current_user, get_db_session, get_workspace, router

_FAKE_WORKSPACE = Path("/tmp/test_workspace")


def _make_project(id: str = "proj1", pm_user_id: str = "ou_pm1"):
    p = MagicMock()
    p.id = id
    p.name = "Test Project"
    p.status = "active"
    p.pm_user_id = pm_user_id
    p.created_at = datetime(2026, 1, 1)
    return p


def _make_prompt_test(
    id: str = "test-uuid-1",
    project_id: str = "proj1",
    status: str = "pending",
    diff_count: int = 3,
    total_count: int = 10,
):
    t = MagicMock()
    t.id = id
    t.project_id = project_id
    t.pipeline_id = "pipeline:proj1"
    t.run_at = datetime(2026, 1, 1, 12, 0, 0)
    t.production_prompt = "Old prompt"
    t.shadow_prompt = "New prompt"
    t.input_sample = []
    t.production_output = []
    t.shadow_output = []
    t.diff_count = diff_count
    t.total_count = total_count
    t.status = status
    t.created_at = datetime(2026, 1, 1)
    return t


def _build_app(current_user: dict, session: AsyncMock) -> TestClient:
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: current_user
    app.dependency_overrides[get_db_session] = lambda: session
    app.dependency_overrides[get_workspace] = lambda: _FAKE_WORKSPACE
    return TestClient(app)


# ---------------------------------------------------------------------------
# GET /api/projects/{id}/prompt-tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_list_prompt_tests_empty(tmp_path):
    """GET /prompt-tests returns empty list when no tests exist."""
    project = _make_project()
    session = AsyncMock()
    session.get = AsyncMock(return_value=project)
    session.execute = AsyncMock(return_value=MagicMock(
        scalars=MagicMock(return_value=MagicMock(all=MagicMock(return_value=[])))
    ))

    user = {"user_id": "ou_pm1", "is_admin": False}
    client = _build_app(user, session)
    resp = client.get("/api/projects/proj1/prompt-tests")
    assert resp.status_code == 200
    assert resp.json() == []


@pytest.mark.asyncio
async def test_list_prompt_tests_returns_records(tmp_path):
    """GET /prompt-tests returns list of PromptTestRecord."""
    project = _make_project()
    pt = _make_prompt_test()
    session = AsyncMock()
    session.get = AsyncMock(return_value=project)
    result_mock = MagicMock()
    result_mock.scalars.return_value.all.return_value = [pt]
    session.execute = AsyncMock(return_value=result_mock)

    user = {"user_id": "ou_pm1", "is_admin": False}
    client = _build_app(user, session)
    resp = client.get("/api/projects/proj1/prompt-tests")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["test_id"] == "test-uuid-1"
    assert data[0]["status"] == "pending"
    assert data[0]["diff_count"] == 3


# ---------------------------------------------------------------------------
# POST /api/projects/{id}/prompt-tests/{test_id}/approve
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_approve_prompt_test_sets_approved(tmp_path):
    """POST /approve sets status to 'approved'."""
    project = _make_project()
    pt = _make_prompt_test()
    session = AsyncMock()
    session.execute = AsyncMock(
        return_value=MagicMock(scalars=MagicMock(return_value=MagicMock(first=MagicMock(return_value=project))))
    )
    session.get = AsyncMock(return_value=pt)
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.add = MagicMock()

    user = {"user_id": "ou_pm1", "is_admin": False}
    client = _build_app(user, session)
    resp = client.post("/api/projects/proj1/prompt-tests/test-uuid-1/approve")
    assert resp.status_code == 200
    assert pt.status == "approved"
    audit_row = session.add.call_args.args[0]
    assert audit_row.change_type == "prompt_test_review"
    assert audit_row.status == "approved"
    assert "explicit review" in audit_row.description


@pytest.mark.asyncio
async def test_approve_prompt_test_404_when_missing(tmp_path):
    """POST /approve returns 404 when test_id not found."""
    project = _make_project()
    session = AsyncMock()
    session.execute = AsyncMock(
        return_value=MagicMock(scalars=MagicMock(return_value=MagicMock(first=MagicMock(return_value=project))))
    )
    session.get = AsyncMock(return_value=None)

    user = {"user_id": "ou_pm1", "is_admin": False}
    client = _build_app(user, session)
    resp = client.post("/api/projects/proj1/prompt-tests/nonexistent/approve")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_approve_prompt_test_requires_pending_status(tmp_path):
    """POST /approve returns 409 when the test is no longer pending."""
    project = _make_project()
    pt = _make_prompt_test(status="approved")
    session = AsyncMock()
    session.execute = AsyncMock(
        return_value=MagicMock(scalars=MagicMock(return_value=MagicMock(first=MagicMock(return_value=project))))
    )
    session.get = AsyncMock(return_value=pt)
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.add = MagicMock()

    user = {"user_id": "ou_pm1", "is_admin": False}
    client = _build_app(user, session)
    resp = client.post("/api/projects/proj1/prompt-tests/test-uuid-1/approve")
    assert resp.status_code == 409
    assert resp.json()["detail"] == "Prompt test is not awaiting review"
    session.add.assert_not_called()
    session.commit.assert_not_awaited()


# ---------------------------------------------------------------------------
# POST /api/projects/{id}/prompt-tests/{test_id}/reject
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_reject_prompt_test_sets_rejected(tmp_path):
    """POST /reject sets status to 'rejected'."""
    project = _make_project()
    pt = _make_prompt_test()
    session = AsyncMock()
    session.execute = AsyncMock(
        return_value=MagicMock(scalars=MagicMock(return_value=MagicMock(first=MagicMock(return_value=project))))
    )
    session.get = AsyncMock(return_value=pt)
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.add = MagicMock()

    user = {"user_id": "ou_pm1", "is_admin": False}
    client = _build_app(user, session)
    resp = client.post("/api/projects/proj1/prompt-tests/test-uuid-1/reject")
    assert resp.status_code == 200
    assert pt.status == "rejected"
    audit_row = session.add.call_args.args[0]
    assert audit_row.change_type == "prompt_test_review"
    assert audit_row.status == "rejected"
