"""Regression tests for dashboard project API id serialization."""

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from hive.gateway.api.projects import get_current_user, get_db_session, router


def _make_project(
    id: str = "proj1",
    *,
    pm_user_id: str = "ou_pm1",
) -> MagicMock:
    project = MagicMock()
    project.id = id
    project.name = "Test Project"
    project.status = "active"
    project.pm_user_id = pm_user_id
    project.created_at = datetime(2026, 1, 1)
    return project


def _make_change(*, change_id: int = 1) -> MagicMock:
    change = MagicMock()
    change.id = change_id
    change.project_id = "proj1"
    change.agent_id = "keeper:proj1"
    change.change_type = "config_update"
    change.description = "Updated config"
    change.triggered_by = "keeper"
    change.status = "applied"
    change.diff_content = None
    change.proposal_risk_level = None
    change.proposal_auto_apply = None
    change.proposal_application_safe = None
    change.proposal_metadata = None
    change.shadow_test_result = None
    change.created_at = datetime(2026, 1, 1)
    return change


def _make_signal(*, signal_id: int = 1, processed: bool = False) -> MagicMock:
    signal = MagicMock()
    signal.id = signal_id
    signal.project_id = "proj1"
    signal.group_id = "gc_group1"
    signal.raw_content = "test signal"
    signal.signal_type = "negative"
    signal.severity = "medium"
    signal.processed = processed
    signal.processed_at = None
    signal.created_at = datetime(2026, 1, 1)
    return signal


def _scalar_result(items: list[object]) -> MagicMock:
    result = MagicMock()
    scalars = MagicMock()
    scalars.all.return_value = items
    scalars.first.return_value = items[0] if items else None
    result.scalars.return_value = scalars
    return result


def _scalar_single(value: int) -> MagicMock:
    result = MagicMock()
    result.scalar.return_value = value
    return result


def _async_gen(session: AsyncMock):
    async def dep():
        yield session

    return dep


@pytest.mark.asyncio
async def test_get_project_changes_stringifies_numeric_change_ids() -> None:
    """The dashboard API always emits string ids for change records."""
    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result([_make_project()]),
        _scalar_single(1),
        _scalar_result([_make_change(change_id=7)]),
    ]

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    response = client.get("/api/projects/proj1/changes")

    assert response.status_code == 200
    assert response.json()["items"][0]["change_id"] == "7"


@pytest.mark.asyncio
async def test_get_project_signals_stringifies_numeric_signal_ids() -> None:
    """The dashboard API always emits string ids for signal records."""
    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result([_make_project()]),
        _scalar_result([_make_signal(signal_id=9)]),
    ]

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session)

    client = TestClient(app)
    response = client.get("/api/projects/proj1/signals")

    assert response.status_code == 200
    assert response.json()[0]["signal_id"] == "9"
