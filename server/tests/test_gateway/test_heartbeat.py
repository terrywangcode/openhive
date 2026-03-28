"""Tests for HEARTBEAT.md and scheduler Keeper heartbeat — issue #30."""

from __future__ import annotations

from pathlib import Path
from textwrap import dedent
from unittest.mock import AsyncMock, MagicMock

import pytest

from hive.agent.config import AgentConfig, LLMConfig, MemoryConfig
from hive.agent.scope import AgentScope


def _make_keeper_config(project_id: str, tmp_path: Path) -> AgentConfig:
    (tmp_path / "MEMORY.md").write_text("", encoding="utf-8")
    return AgentConfig(
        agent_id=f"keeper:{project_id}",
        role="keeper",
        system_prompt="test",
        scope=AgentScope(project_id=project_id, agent_id=f"keeper:{project_id}"),
        memory_config=MemoryConfig(path=str(tmp_path / "MEMORY.md")),
        llm=LLMConfig(model="qwen3-max"),
        tools=[],
    )


# ---------------------------------------------------------------------------
# #30-a — _ensure_heartbeat_md creates default stub
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_ensure_heartbeat_md_creates_stub(tmp_path):
    """memory.load() creates HEARTBEAT.md stub for Keeper when file is absent."""
    from hive.agent.config import MemoryConfig
    from hive.agent.memory import MemorySystem

    memory_path = tmp_path / "MEMORY.md"
    memory_path.write_text("# Memory\n", encoding="utf-8")
    mem = MemorySystem(MemoryConfig(path=str(memory_path), max_tokens=4000, compact_enabled=True))

    # Load triggers _ensure_heartbeat_md (and _ensure_identity_md)
    await mem.load()

    hb_path = tmp_path / "HEARTBEAT.md"
    assert hb_path.exists(), "HEARTBEAT.md stub must be created on first load for Keeper"
    content = hb_path.read_text(encoding="utf-8")
    # Must contain at least one checklist item
    assert "- [ ]" in content, "HEARTBEAT.md must contain markdown checklist items"


@pytest.mark.asyncio
async def test_ensure_heartbeat_md_not_created_for_scout(tmp_path):
    """HEARTBEAT.md stub is NOT created for Scout agents (compact_enabled=False)."""
    from hive.agent.config import MemoryConfig
    from hive.agent.memory import MemorySystem

    memory_path = tmp_path / "MEMORY.md"
    memory_path.write_text("# Memory\n", encoding="utf-8")
    mem = MemorySystem(MemoryConfig(path=str(memory_path), max_tokens=500, compact_enabled=False))

    await mem.load()

    assert not (tmp_path / "HEARTBEAT.md").exists(), "HEARTBEAT.md must NOT be created for Scouts"


# ---------------------------------------------------------------------------
# #30-b — scheduler.register_keeper_heartbeat creates a 30-min cron job
# ---------------------------------------------------------------------------


def test_register_keeper_heartbeat_adds_scheduled_job(tmp_path):
    """register_keeper_heartbeat adds a cron job that fires every 30 minutes."""
    from contextlib import asynccontextmanager
    from hive.gateway.scheduler import HiveScheduler

    pool = MagicMock()

    @asynccontextmanager
    async def session_factory():
        yield MagicMock()

    scheduler = HiveScheduler(pool=pool, session_factory=session_factory, workspace=tmp_path)
    # Don't start the scheduler (requires running event loop); just check job registration

    keeper_config = _make_keeper_config("proj_hb", tmp_path)
    scheduler.register_keeper_heartbeat("proj_hb", keeper_config)

    job_ids = {job.id for job in scheduler._scheduler.get_jobs()}
    assert any("heartbeat" in jid and "proj_hb" in jid for jid in job_ids), (
        f"Expected a keeper heartbeat job for proj_hb in {job_ids}"
    )


def test_register_keeper_heartbeat_uses_heartbeat_md_as_prompt(tmp_path):
    """The registered job uses HEARTBEAT.md as its prompt_file."""
    from contextlib import asynccontextmanager
    from hive.gateway.scheduler import HiveScheduler

    pool = MagicMock()

    @asynccontextmanager
    async def session_factory():
        yield MagicMock()

    scheduler = HiveScheduler(pool=pool, session_factory=session_factory, workspace=tmp_path)

    keeper_config = _make_keeper_config("proj_hb2", tmp_path)
    scheduler.register_keeper_heartbeat("proj_hb2", keeper_config)

    jobs = scheduler._scheduler.get_jobs()
    hb_job = next((j for j in jobs if "proj_hb2" in j.id and "heartbeat" in j.id), None)
    assert hb_job is not None, "Heartbeat job not found"

    # The job args should include task_config with prompt_file=HEARTBEAT.md
    args = hb_job.args
    task_config = next((a for a in args if isinstance(a, dict)), None)
    assert task_config is not None
    assert task_config.get("prompt_file") == "HEARTBEAT.md", (
        f"Expected prompt_file='HEARTBEAT.md', got: {task_config}"
    )
