"""Additional ForagerRunner coverage — YAML error, drain_and_stop."""

import asyncio
from pathlib import Path

import pytest

from hive.errors import ConfigError
from hive.forager.runner import ForagerRunner


def _write_pipeline(tmp_path: Path, project_id: str, content: str) -> None:
    d = tmp_path / project_id / "pipeline"
    d.mkdir(parents=True)
    (d / "pipeline.yaml").write_text(content, encoding="utf-8")


def test_load_raises_config_error_on_yaml_parse_error(tmp_path):
    """A file with truly invalid YAML (e.g. tab in wrong place) raises ConfigError."""
    _write_pipeline(tmp_path, "bad", "key: [unclosed")
    runner = ForagerRunner(workspace=tmp_path)
    with pytest.raises(ConfigError):
        runner.load_pipeline_config("bad")


@pytest.mark.asyncio
async def test_drain_and_stop_waits_for_running_task(tmp_path):
    """drain_and_stop waits for an active task to finish."""
    runner = ForagerRunner(workspace=tmp_path)

    finished = False

    async def _slow():
        nonlocal finished
        await asyncio.sleep(0.05)
        finished = True

    task = asyncio.create_task(_slow())
    runner._running["proj_x:pipeline"] = task

    await runner.drain_and_stop("proj_x")
    assert finished is True


@pytest.mark.asyncio
async def test_drain_and_stop_noop_when_no_running_task(tmp_path):
    """drain_and_stop does nothing if no task is running."""
    runner = ForagerRunner(workspace=tmp_path)
    # Should not raise
    await runner.drain_and_stop("proj_that_has_no_task")


@pytest.mark.asyncio
async def test_drain_and_stop_noop_when_task_already_done(tmp_path):
    runner = ForagerRunner(workspace=tmp_path)

    async def _instant():
        pass

    task = asyncio.create_task(_instant())
    await task  # let it complete

    runner._running["proj_y:pipeline"] = task
    await runner.drain_and_stop("proj_y")  # should not raise
