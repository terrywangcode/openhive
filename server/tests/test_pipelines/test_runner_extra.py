"""Additional PipelineRunner coverage — YAML error, drain_and_stop."""

import asyncio
from pathlib import Path

import pytest

from hive.errors import ConfigError
from hive.pipelines.runner import PipelineRunner


def _write_pipeline(tmp_path: Path, project_id: str, content: str) -> None:
    d = tmp_path / project_id / "pipeline"
    d.mkdir(parents=True)
    (d / "pipeline.yaml").write_text(content, encoding="utf-8")


def test_load_raises_config_error_on_yaml_parse_error(tmp_path):
    """A file with truly invalid YAML (e.g. tab in wrong place) raises ConfigError."""
    _write_pipeline(tmp_path, "bad", "key: [unclosed")
    runner = PipelineRunner(workspace=tmp_path)
    with pytest.raises(ConfigError):
        runner.load_pipeline_config("bad")


@pytest.mark.asyncio
async def test_drain_and_stop_waits_for_running_task(tmp_path):
    """drain_and_stop waits for an active task to finish."""
    runner = PipelineRunner(workspace=tmp_path)

    finished = False

    async def _slow():
        nonlocal finished
        await asyncio.sleep(0.05)
        finished = True

    task = asyncio.create_task(_slow())
    runner._running["proj_x:pipeline"] = task

    result = await runner.drain_and_stop("proj_x")
    assert finished is True
    assert result.status == "drained"


@pytest.mark.asyncio
async def test_drain_and_stop_noop_when_no_running_task(tmp_path):
    """drain_and_stop does nothing if no task is running."""
    runner = PipelineRunner(workspace=tmp_path)
    result = await runner.drain_and_stop("proj_that_has_no_task")
    assert result.status == "drained"


@pytest.mark.asyncio
async def test_drain_and_stop_noop_when_task_already_done(tmp_path):
    runner = PipelineRunner(workspace=tmp_path)

    async def _instant():
        pass

    task = asyncio.create_task(_instant())
    await task  # let it complete

    runner._running["proj_y:pipeline"] = task
    result = await runner.drain_and_stop("proj_y")
    assert result.status == "drained"


@pytest.mark.asyncio
async def test_run_rejects_new_work_while_draining(tmp_path):
    _write_pipeline(
        tmp_path,
        "proj_drain",
        """
project_id: proj_drain
pipeline_name: drain-pipeline
steps:
  - step1
""".strip(),
    )
    runner = PipelineRunner(workspace=tmp_path)
    await runner.drain_and_stop("proj_drain")

    result = await runner.run("proj_drain")

    assert result.success is False
    assert "draining" in (result.error or "").lower()


@pytest.mark.asyncio
async def test_drain_and_stop_reports_timeout(tmp_path):
    runner = PipelineRunner(workspace=tmp_path)

    async def _slow():
        await asyncio.sleep(0.2)

    task = asyncio.create_task(_slow())
    runner._running["proj_timeout:pipeline"] = task
    try:
        result = await runner.drain_and_stop("proj_timeout", timeout_seconds=0.01)
        assert result.status == "timed_out"
        assert "timed out" in result.detail.lower()
    finally:
        await task
