"""Tests for HiveScheduler forager integration — run_forager task config."""

from contextlib import asynccontextmanager
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import yaml

from hive.gateway.scheduler import HiveScheduler


def _make_scheduler(tmp_path, forager_manager=None):
    @asynccontextmanager
    async def sf():
        yield MagicMock()

    return HiveScheduler(
        pool=MagicMock(),
        session_factory=sf,
        workspace=tmp_path,
        forager_manager=forager_manager,
    )


@pytest.mark.asyncio
async def test_forager_triggered_when_run_forager_is_true(tmp_path):
    """If task_config has run_forager=true, ForagerManager.trigger() must be called."""
    proj_dir = tmp_path / "proj_f"
    proj_dir.mkdir()
    (proj_dir / "config.yaml").write_text(
        yaml.dump({
            "project": {"id": "proj_f", "name": "F"},
            "keeper_identity": {"name": "K"},
            "schedules": {},
        }),
        encoding="utf-8",
    )
    (proj_dir / "MEMORY.md").write_text("", encoding="utf-8")

    forager_manager = MagicMock()
    forager_manager.trigger = AsyncMock(return_value=MagicMock(success=True))

    keeper_mock = MagicMock()
    keeper_mock.run = AsyncMock(return_value="ok")
    pool_mock = MagicMock()
    pool_mock.get_or_create = AsyncMock(return_value=keeper_mock)

    @asynccontextmanager
    async def sf():
        yield MagicMock()

    scheduler = HiveScheduler(
        pool=pool_mock,
        session_factory=sf,
        workspace=tmp_path,
        forager_manager=forager_manager,
    )

    await scheduler._execute_task(
        "proj_f",
        "pipeline",
        {"run_forager": True, "prompt": "run the pipeline"},
    )

    forager_manager.trigger.assert_called_once_with("proj_f")
    keeper_mock.run.assert_called_once()


@pytest.mark.asyncio
async def test_forager_not_triggered_when_run_forager_is_false(tmp_path):
    """Without run_forager=true, ForagerManager.trigger() must NOT be called."""
    proj_dir = tmp_path / "proj_g"
    proj_dir.mkdir()
    (proj_dir / "config.yaml").write_text(
        yaml.dump({
            "project": {"id": "proj_g", "name": "G"},
            "keeper_identity": {"name": "K"},
            "schedules": {},
        }),
        encoding="utf-8",
    )
    (proj_dir / "MEMORY.md").write_text("", encoding="utf-8")

    forager_manager = MagicMock()
    forager_manager.trigger = AsyncMock()

    keeper_mock = MagicMock()
    keeper_mock.run = AsyncMock(return_value="ok")
    pool_mock = MagicMock()
    pool_mock.get_or_create = AsyncMock(return_value=keeper_mock)

    @asynccontextmanager
    async def sf():
        yield MagicMock()

    scheduler = HiveScheduler(
        pool=pool_mock,
        session_factory=sf,
        workspace=tmp_path,
        forager_manager=forager_manager,
    )

    await scheduler._execute_task(
        "proj_g",
        "heartbeat",
        {"prompt": "check status"},
    )

    forager_manager.trigger.assert_not_called()


@pytest.mark.asyncio
async def test_forager_not_triggered_when_no_manager(tmp_path):
    """run_forager=true with no forager_manager must not raise."""
    proj_dir = tmp_path / "proj_h"
    proj_dir.mkdir()
    (proj_dir / "config.yaml").write_text(
        yaml.dump({
            "project": {"id": "proj_h", "name": "H"},
            "keeper_identity": {"name": "K"},
            "schedules": {},
        }),
        encoding="utf-8",
    )
    (proj_dir / "MEMORY.md").write_text("", encoding="utf-8")

    keeper_mock = MagicMock()
    keeper_mock.run = AsyncMock(return_value="ok")
    pool_mock = MagicMock()
    pool_mock.get_or_create = AsyncMock(return_value=keeper_mock)

    @asynccontextmanager
    async def sf():
        yield MagicMock()

    scheduler = HiveScheduler(
        pool=pool_mock,
        session_factory=sf,
        workspace=tmp_path,
        forager_manager=None,  # no manager
    )

    # Should not raise
    await scheduler._execute_task(
        "proj_h",
        "pipeline",
        {"run_forager": True, "prompt": "run"},
    )
