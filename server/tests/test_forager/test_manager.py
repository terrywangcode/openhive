"""Tests for ForagerManager — status tracking, history, and drain."""

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from hive.forager.manager import ForagerManager
from hive.forager.runner import PipelineRunResult


def _run_result(success: bool, pipeline: str = "p1", project: str = "proj") -> PipelineRunResult:
    return PipelineRunResult(
        pipeline_name=pipeline,
        project_id=project,
        started_at="2026-03-22T10:00:00",
        completed_at="2026-03-22T10:01:00",
        success=success,
        stage_results={},
        error=None if success else "step error",
    )


@pytest.mark.asyncio
async def test_trigger_returns_run_result(tmp_path):
    manager = ForagerManager(workspace=tmp_path)
    manager._runner.run = AsyncMock(return_value=_run_result(True))

    result = await manager.trigger("proj_a")
    assert result.success is True


@pytest.mark.asyncio
async def test_trigger_records_history(tmp_path):
    manager = ForagerManager(workspace=tmp_path)
    manager._runner.run = AsyncMock(return_value=_run_result(True))

    await manager.trigger("proj_a")
    assert len(manager._history["proj_a"]) == 1


@pytest.mark.asyncio
async def test_history_capped_at_max(tmp_path):
    from hive.forager.manager import _MAX_HISTORY

    manager = ForagerManager(workspace=tmp_path)
    for _ in range(_MAX_HISTORY + 5):
        manager._runner.run = AsyncMock(return_value=_run_result(True))
        await manager.trigger("proj_a")

    assert len(manager._history["proj_a"]) == _MAX_HISTORY


def test_get_status_no_history(tmp_path):
    manager = ForagerManager(workspace=tmp_path)
    status = manager.get_status("proj_new")
    assert status["last_run"] is None
    assert status["consecutive_failures"] == 0


def test_get_status_with_history(tmp_path):
    manager = ForagerManager(workspace=tmp_path)
    manager._record("proj_b", _run_result(True))
    manager._record("proj_b", _run_result(False))
    manager._record("proj_b", _run_result(False))

    status = manager.get_status("proj_b")
    assert status["consecutive_failures"] == 2
    assert status["last_success"] is False
    assert len(status["history"]) == 3


def test_get_status_resets_consecutive_failures_on_success(tmp_path):
    manager = ForagerManager(workspace=tmp_path)
    manager._record("proj_c", _run_result(False))
    manager._record("proj_c", _run_result(False))
    manager._record("proj_c", _run_result(True))  # success resets counter

    status = manager.get_status("proj_c")
    assert status["consecutive_failures"] == 0
    assert status["last_success"] is True


def test_get_status_history_limited_to_5_in_summary(tmp_path):
    manager = ForagerManager(workspace=tmp_path)
    for _ in range(8):
        manager._record("proj_d", _run_result(True))

    status = manager.get_status("proj_d")
    assert len(status["history"]) <= 5
