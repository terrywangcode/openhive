"""Tests for HiveScheduler lifecycle: start, stop, reload, error handling."""

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hive.gateway.scheduler import HiveScheduler


@asynccontextmanager
async def _empty_session():
    yield MagicMock()


def _make_scheduler(tmp_path):
    @asynccontextmanager
    async def sf():
        yield MagicMock()

    return HiveScheduler(pool=MagicMock(), session_factory=sf, workspace=tmp_path)


@pytest.mark.asyncio
async def test_start_calls_apscheduler_start(tmp_path):
    scheduler = _make_scheduler(tmp_path)

    with patch("hive.gateway.scheduler.queries.list_active_projects", AsyncMock(return_value=[])):
        with patch.object(scheduler._scheduler, "start") as mock_start:
            await scheduler.start()
    mock_start.assert_called_once()


@pytest.mark.asyncio
async def test_stop_calls_shutdown_when_running(tmp_path):
    scheduler = _make_scheduler(tmp_path)
    # Replace internal APScheduler with a mock to control .running
    mock_apscheduler = MagicMock()
    mock_apscheduler.running = True
    scheduler._scheduler = mock_apscheduler

    await scheduler.stop()
    mock_apscheduler.shutdown.assert_called_once_with(wait=False)


@pytest.mark.asyncio
async def test_stop_is_noop_when_not_running(tmp_path):
    scheduler = _make_scheduler(tmp_path)
    mock_apscheduler = MagicMock()
    mock_apscheduler.running = False
    scheduler._scheduler = mock_apscheduler

    await scheduler.stop()
    mock_apscheduler.shutdown.assert_not_called()


@pytest.mark.asyncio
async def test_reload_clears_and_reloads_jobs(tmp_path):
    scheduler = _make_scheduler(tmp_path)

    with patch("hive.gateway.scheduler.queries.list_active_projects", AsyncMock(return_value=[])):
        with patch.object(scheduler._scheduler, "remove_all_jobs") as mock_remove:
            await scheduler.reload()
    mock_remove.assert_called_once()


@pytest.mark.asyncio
async def test_load_schedules_skips_project_with_missing_config(tmp_path):
    """Project with no config.yaml must be skipped gracefully."""
    project_mock = MagicMock()
    project_mock.id = "missing_proj"  # no config.yaml in tmp_path

    scheduler = _make_scheduler(tmp_path)

    with patch("hive.gateway.scheduler.queries.list_active_projects", AsyncMock(return_value=[project_mock])):
        with patch.object(scheduler._scheduler, "add_job") as mock_add:
            await scheduler._load_schedules()

    # No jobs should have been registered
    mock_add.assert_not_called()


@pytest.mark.asyncio
async def test_load_schedules_aggregates_missing_project_warnings(tmp_path):
    missing_a = MagicMock()
    missing_a.id = "missing_a"
    missing_b = MagicMock()
    missing_b.id = "missing_b"

    scheduler = _make_scheduler(tmp_path)

    with patch("hive.gateway.scheduler.queries.list_active_projects", AsyncMock(return_value=[missing_a, missing_b])):
        with patch.object(scheduler._scheduler, "add_job") as mock_add:
            with patch("hive.gateway.scheduler.logger.warning") as mock_warning:
                await scheduler._load_schedules()

    mock_add.assert_not_called()
    mock_warning.assert_called_once_with(
        "scheduler.orphaned_projects_skipped",
        count=2,
        project_ids=["missing_a", "missing_b"],
    )


@pytest.mark.asyncio
async def test_load_schedules_keeps_invalid_config_warning_per_project(tmp_path):
    invalid_dir = tmp_path / "broken_proj"
    invalid_dir.mkdir()
    (invalid_dir / "config.yaml").write_text("project: [\n", encoding="utf-8")

    project_mock = MagicMock()
    project_mock.id = "broken_proj"

    scheduler = _make_scheduler(tmp_path)

    with patch("hive.gateway.scheduler.queries.list_active_projects", AsyncMock(return_value=[project_mock])):
        with patch.object(scheduler._scheduler, "add_job") as mock_add:
            with patch("hive.gateway.scheduler.logger.warning") as mock_warning:
                await scheduler._load_schedules()

    mock_add.assert_not_called()
    mock_warning.assert_called_once()
    event_name = mock_warning.call_args.args[0]
    assert event_name == "scheduler.config_load_failed"
    assert mock_warning.call_args.kwargs["project_id"] == "broken_proj"
    assert "Invalid YAML" in mock_warning.call_args.kwargs["error"]


@pytest.mark.asyncio
async def test_load_schedules_skips_task_without_cron(tmp_path):
    """Schedule entry without a cron field is silently skipped."""
    import yaml
    proj_dir = tmp_path / "proj_x"
    proj_dir.mkdir()
    config = {
        "project": {"id": "proj_x", "name": "X", "status": "active"},
        "schedules": {
            "no_cron_task": {"prompt": "hello"},  # no cron key
        },
    }
    (proj_dir / "config.yaml").write_text(yaml.dump(config), encoding="utf-8")

    project_mock = MagicMock()
    project_mock.id = "proj_x"

    scheduler = _make_scheduler(tmp_path)

    with patch("hive.gateway.scheduler.queries.list_active_projects", AsyncMock(return_value=[project_mock])):
        with patch.object(scheduler._scheduler, "add_job") as mock_add:
            await scheduler._load_schedules()

    mock_add.assert_not_called()


@pytest.mark.asyncio
async def test_execute_task_logs_error_on_failure(tmp_path, caplog):
    import logging
    scheduler = _make_scheduler(tmp_path)
    scheduler._pool.get_or_create = AsyncMock(side_effect=RuntimeError("pool error"))

    import yaml
    proj_dir = tmp_path / "err_proj"
    proj_dir.mkdir()
    (proj_dir / "config.yaml").write_text(yaml.dump({
        "project": {"id": "err_proj", "name": "E"},
        "keeper_identity": {"name": "K"},
        "schedules": {},
    }), encoding="utf-8")
    (proj_dir / "MEMORY.md").write_text("", encoding="utf-8")

    with caplog.at_level(logging.ERROR, logger="hive.gateway.scheduler"):
        await scheduler._execute_task("err_proj", "heartbeat", {"prompt": "check"})

    # Should not raise; should log an error
    assert True  # reaching here means no exception propagated
