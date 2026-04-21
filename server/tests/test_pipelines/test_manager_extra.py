"""Additional PipelineManager coverage — drain_all."""

import asyncio

import pytest

from hive.pipelines.manager import PipelineManager


@pytest.mark.asyncio
async def test_drain_all_calls_drain_for_each_running_pipeline(tmp_path):
    manager = PipelineManager(workspace=tmp_path)

    # Plant two fake in-flight tasks
    async def _slow():
        await asyncio.sleep(0.05)

    t1 = asyncio.create_task(_slow())
    t2 = asyncio.create_task(_slow())
    manager._runner._running["proj_a:pipeline"] = t1
    manager._runner._running["proj_b:pipeline"] = t2

    results = await manager.drain_all()

    # Both tasks should have completed
    assert t1.done()
    assert t2.done()
    assert results["proj_a"].status == "drained"
    assert results["proj_b"].status == "drained"


@pytest.mark.asyncio
async def test_drain_all_noop_when_nothing_running(tmp_path):
    manager = PipelineManager(workspace=tmp_path)
    assert await manager.drain_all() == {}


@pytest.mark.asyncio
async def test_finish_drain_updates_manager_status(tmp_path):
    manager = PipelineManager(workspace=tmp_path)

    await manager.drain_project("proj_status")
    manager.finish_drain("proj_status")

    status = manager.get_status("proj_status")
    assert status["drain_status"] == "accepting_work"
