"""Tests for dev task query helpers."""

from __future__ import annotations

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from hive.db.queries import (
    create_dev_task,
    create_dev_task_event,
    get_dev_task,
    list_dev_task_events,
)


def _make_session() -> AsyncMock:
    session = AsyncMock()
    session.add = MagicMock()
    session.flush = AsyncMock()
    session.execute = AsyncMock()
    return session


def _task_row(**overrides):
    row = MagicMock()
    row.id = overrides.get("id", "task_1")
    row.project_id = overrides.get("project_id", "proj_1")
    row.requested_by = overrides.get("requested_by", "pm_user")
    row.requested_via_agent_id = overrides.get("requested_via_agent_id", "keeper:proj_1")
    row.backend = overrides.get("backend", "codex")
    row.task_type = overrides.get("task_type", "modify_skill")
    row.status = overrides.get("status", "queued")
    row.network_mode = overrides.get("network_mode", "disabled")
    row.target_paths = overrides.get("target_paths", ["server/skills/demo"])
    row.prompt = overrides.get("prompt", "Update the skill.")
    row.acceptance_criteria = overrides.get("acceptance_criteria", ["Tests pass"])
    row.created_at = overrides.get("created_at", datetime(2026, 4, 2, 9, 0, 0))
    return row


def _event_row(**overrides):
    row = MagicMock()
    row.id = overrides.get("id", 1)
    row.task_id = overrides.get("task_id", "task_1")
    row.project_id = overrides.get("project_id", "proj_1")
    row.event_type = overrides.get("event_type", "created")
    row.payload = overrides.get("payload", {"status": "queued"})
    row.created_at = overrides.get("created_at", datetime(2026, 4, 2, 9, 0, 0))
    return row


def _scalar_result(rows: list[object]) -> MagicMock:
    result = MagicMock()
    result.scalars.return_value.all.return_value = rows
    result.scalars.return_value.first.return_value = rows[0] if rows else None
    return result


@pytest.mark.asyncio
async def test_create_dev_task_sets_queued_defaults():
    db = _make_session()

    task = await create_dev_task(
        db,
        project_id="proj_1",
        requested_by="pm_user",
        requested_via_agent_id="keeper:proj_1",
        backend="codex",
        task_type="modify_skill",
        network_mode="disabled",
        target_paths=["server/skills/demo"],
        prompt="Update the skill.",
        acceptance_criteria=["Tests pass"],
    )

    assert task.project_id == "proj_1"
    assert task.status == "queued"
    assert task.network_mode == "disabled"
    db.add.assert_called_once_with(task)
    db.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_create_dev_task_event_defaults_payload_to_empty_dict():
    db = _make_session()

    event = await create_dev_task_event(
        db,
        task_id="task_1",
        project_id="proj_1",
        event_type="created",
    )

    assert event.task_id == "task_1"
    assert event.project_id == "proj_1"
    assert event.payload == {}
    db.add.assert_called_once_with(event)
    db.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_get_dev_task_returns_project_scoped_row():
    db = _make_session()
    db.execute.return_value = _scalar_result([_task_row()])

    row = await get_dev_task(db, project_id="proj_1", task_id="task_1")

    assert row is not None
    assert row.id == "task_1"


@pytest.mark.asyncio
async def test_list_dev_task_events_returns_ordered_rows():
    db = _make_session()
    db.execute.return_value = _scalar_result([_event_row(id=1), _event_row(id=2, event_type="queued")])

    rows = await list_dev_task_events(db, project_id="proj_1", task_id="task_1")

    assert [row.id for row in rows] == [1, 2]
