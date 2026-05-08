"""Tests for dev task query helpers."""

from __future__ import annotations

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from hive.db.queries import (
    create_dev_task,
    create_dev_task_checkpoint,
    create_dev_task_event,
    create_sandbox_run,
    create_sandbox_run_attempt,
    get_dev_task,
    get_latest_sandbox_run_attempt,
    get_sandbox_run,
    list_dev_task_checkpoints,
    list_dev_task_events,
    list_sandbox_run_attempts,
    update_sandbox_run,
    update_sandbox_run_attempt,
    update_sandbox_run_current_metadata,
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
    row.recipe_id = overrides.get("recipe_id")
    row.execution_profile_id = overrides.get("execution_profile_id")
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


def _checkpoint_row(**overrides):
    row = MagicMock()
    row.id = overrides.get("id", 1)
    row.task_id = overrides.get("task_id", "task_1")
    row.project_id = overrides.get("project_id", "proj_1")
    row.sequence_no = overrides.get("sequence_no", 1)
    row.phase = overrides.get("phase", "implementing")
    row.phase_label = overrides.get("phase_label", "Implementing")
    row.progress_percent = overrides.get("progress_percent", 45)
    row.payload = overrides.get("payload", {"summary": "Writing code"})
    row.created_at = overrides.get("created_at", datetime(2026, 4, 2, 9, 5, 0))
    return row


def _attempt_row(**overrides):
    row = MagicMock()
    row.id = overrides.get("id", 1)
    row.task_id = overrides.get("task_id", "task_1")
    row.project_id = overrides.get("project_id", "proj_1")
    row.attempt_no = overrides.get("attempt_no", 1)
    row.backend = overrides.get("backend", "codex")
    row.backend_run_id = overrides.get("backend_run_id", "run_1")
    row.status = overrides.get("status", "running")
    row.created_at = overrides.get("created_at", datetime(2026, 4, 2, 9, 0, 0))
    return row


def _scalar_result(rows: list[object]) -> MagicMock:
    result = MagicMock()
    result.scalars.return_value.all.return_value = rows
    result.scalars.return_value.first.return_value = rows[0] if rows else None
    return result


def _scalar_one_result(value: object) -> MagicMock:
    result = MagicMock()
    result.scalar_one.return_value = value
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
        recipe_id="recipe.tabular_analysis",
        execution_profile_id="profile.tabular_transform",
        target_paths=["server/skills/demo"],
        prompt="Update the skill.",
        acceptance_criteria=["Tests pass"],
    )

    assert task.project_id == "proj_1"
    assert task.status == "queued"
    assert task.network_mode == "disabled"
    assert task.recipe_id == "recipe.tabular_analysis"
    assert task.execution_profile_id == "profile.tabular_transform"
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
async def test_create_dev_task_checkpoint_assigns_next_sequence():
    db = _make_session()
    db.execute.return_value = _scalar_one_result(2)

    checkpoint = await create_dev_task_checkpoint(
        db,
        task_id="task_1",
        project_id="proj_1",
        phase="validating",
        phase_label="Validating",
        progress_percent=70,
        payload={"summary": "Running tests"},
    )

    assert checkpoint.task_id == "task_1"
    assert checkpoint.project_id == "proj_1"
    assert checkpoint.sequence_no == 3
    assert checkpoint.phase == "validating"
    assert checkpoint.phase_label == "Validating"
    assert checkpoint.progress_percent == 70
    assert checkpoint.payload == {"summary": "Running tests"}
    db.add.assert_called_once_with(checkpoint)
    db.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_create_dev_task_checkpoint_rejects_invalid_progress():
    db = _make_session()

    with pytest.raises(ValueError, match="progress_percent"):
        await create_dev_task_checkpoint(
            db,
            task_id="task_1",
            project_id="proj_1",
            phase="invalid",
            phase_label="Invalid",
            progress_percent=120,
        )

    db.add.assert_not_called()
    db.flush.assert_not_awaited()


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


@pytest.mark.asyncio
async def test_list_dev_task_checkpoints_returns_ordered_rows():
    db = _make_session()
    db.execute.return_value = _scalar_result(
        [_checkpoint_row(sequence_no=1), _checkpoint_row(id=2, sequence_no=2, phase="validating")]
    )

    rows = await list_dev_task_checkpoints(db, project_id="proj_1", task_id="task_1")

    assert [row.sequence_no for row in rows] == [1, 2]


@pytest.mark.asyncio
async def test_create_and_update_sandbox_run_metadata():
    db = _make_session()

    row = await create_sandbox_run(
        db,
        task_id="task_1",
        project_id="proj_1",
        backend="codex",
        backend_run_id="run_1",
        status="running",
        execution_class="sandbox_local",
        command_argv=["codex", "exec"],
        workspace_path="/sandbox/tasks/task_1/repo",
    )

    assert row.task_id == "task_1"
    assert row.backend_run_id == "run_1"
    db.add.assert_called_once_with(row)
    db.flush.assert_awaited_once()

    db.flush.reset_mock()
    await update_sandbox_run(db, row, status="completed")
    assert row.status == "completed"
    db.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_get_sandbox_run_returns_row():
    db = _make_session()
    sandbox_row = MagicMock()
    sandbox_row.task_id = "task_1"
    db.execute.return_value = _scalar_result([sandbox_row])

    row = await get_sandbox_run(db, task_id="task_1")

    assert row is sandbox_row


@pytest.mark.asyncio
async def test_create_sandbox_run_attempt_assigns_next_attempt_number():
    db = _make_session()
    db.execute.return_value = _scalar_one_result(2)

    row = await create_sandbox_run_attempt(
        db,
        task_id="task_1",
        project_id="proj_1",
        backend="codex",
        backend_run_id="run_3",
        status="running",
        execution_class="sandbox_local",
        command_argv=["codex", "exec"],
        workspace_path="/sandbox/tasks/task_1/repo",
    )

    assert row.task_id == "task_1"
    assert row.project_id == "proj_1"
    assert row.attempt_no == 3
    assert row.backend_run_id == "run_3"
    db.add.assert_called_once_with(row)
    db.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_list_sandbox_run_attempts_returns_project_scoped_ordered_rows():
    db = _make_session()
    db.execute.return_value = _scalar_result(
        [_attempt_row(attempt_no=1), _attempt_row(id=2, attempt_no=2, backend_run_id="run_2")]
    )

    rows = await list_sandbox_run_attempts(db, project_id="proj_1", task_id="task_1")

    assert [row.attempt_no for row in rows] == [1, 2]


@pytest.mark.asyncio
async def test_get_latest_sandbox_run_attempt_returns_newest_row():
    db = _make_session()
    attempt = _attempt_row(attempt_no=2, backend_run_id="run_2")
    db.execute.return_value = _scalar_result([attempt])

    row = await get_latest_sandbox_run_attempt(db, task_id="task_1")

    assert row is attempt


@pytest.mark.asyncio
async def test_update_sandbox_run_attempt_metadata():
    db = _make_session()
    attempt = _attempt_row(status="running")

    await update_sandbox_run_attempt(db, attempt, status="failed", pid=456)

    assert attempt.status == "failed"
    assert attempt.pid == 456
    db.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_update_sandbox_run_current_metadata_replaces_runtime_mapping():
    db = _make_session()
    row = MagicMock()
    row.status = "stale"
    row.pid = 123

    await update_sandbox_run_current_metadata(
        db,
        row,
        backend="codex",
        backend_run_id="run_resume",
        status="running",
        execution_class="sandbox_local",
        command_argv=["codex", "exec"],
        workspace_path="/sandbox/tasks/task_1/repo",
        log_root="/sandbox/tasks/task_1/logs",
        pid=456,
        finished_at=None,
    )

    assert row.backend_run_id == "run_resume"
    assert row.status == "running"
    assert row.pid == 456
    assert row.finished_at is None
    assert row.command_argv == ["codex", "exec"]
    db.flush.assert_awaited_once()
