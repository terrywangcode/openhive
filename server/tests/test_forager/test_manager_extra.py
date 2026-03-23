"""Additional ForagerManager coverage — drain_all."""

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from hive.forager.manager import ForagerManager
from hive.forager.runner import PipelineRunResult


@pytest.mark.asyncio
async def test_drain_all_calls_drain_for_each_running_pipeline(tmp_path):
    manager = ForagerManager(workspace=tmp_path)

    # Plant two fake in-flight tasks
    async def _slow():
        await asyncio.sleep(0.05)

    t1 = asyncio.create_task(_slow())
    t2 = asyncio.create_task(_slow())
    manager._runner._running["proj_a:pipeline"] = t1
    manager._runner._running["proj_b:pipeline"] = t2

    await manager.drain_all()

    # Both tasks should have completed
    assert t1.done()
    assert t2.done()


@pytest.mark.asyncio
async def test_drain_all_noop_when_nothing_running(tmp_path):
    manager = ForagerManager(workspace=tmp_path)
    # Should not raise
    await manager.drain_all()
