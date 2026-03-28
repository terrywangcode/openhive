"""Tests for MemorySystem date-log loading with time-decay truncation."""

from datetime import date, timedelta

import pytest

from hive.agent.config import MemoryConfig
from hive.agent.memory import MemorySystem


def _keeper_config(path: str) -> MemoryConfig:
    return MemoryConfig(path=path, max_tokens=10000, compact_enabled=True)


@pytest.mark.asyncio
async def test_date_logs_loaded_for_today(tmp_path):
    mem_file = tmp_path / "MEMORY.md"
    mem_file.write_text("", encoding="utf-8")
    log_dir = tmp_path / "memory"
    log_dir.mkdir()

    today_log = log_dir / f"{date.today().isoformat()}.md"
    today_log.write_text("Today's conversation summary.", encoding="utf-8")

    mem = MemorySystem(_keeper_config(str(mem_file)))
    result = await mem.load()

    assert "Today's conversation summary" in result
    assert "Recent Logs" in result


@pytest.mark.asyncio
async def test_date_logs_older_than_2_days_are_truncated(tmp_path):
    mem_file = tmp_path / "MEMORY.md"
    mem_file.write_text("", encoding="utf-8")
    log_dir = tmp_path / "memory"
    log_dir.mkdir()

    # 3-day-old log with a long body
    old_date = date.today() - timedelta(days=3)
    old_log = log_dir / f"{old_date.isoformat()}.md"
    old_log.write_text("x" * 1000, encoding="utf-8")  # 1000 chars, should be truncated to 500

    mem = MemorySystem(_keeper_config(str(mem_file)))
    result = await mem.load()

    # Should contain truncation marker
    assert "(truncated)" in result
    # Should NOT contain the full 1000-char content untruncated
    assert "x" * 501 not in result


@pytest.mark.asyncio
async def test_date_logs_today_and_yesterday_not_truncated(tmp_path):
    mem_file = tmp_path / "MEMORY.md"
    mem_file.write_text("", encoding="utf-8")
    log_dir = tmp_path / "memory"
    log_dir.mkdir()

    yesterday = date.today() - timedelta(days=1)
    log = log_dir / f"{yesterday.isoformat()}.md"
    log.write_text("y" * 600, encoding="utf-8")

    mem = MemorySystem(_keeper_config(str(mem_file)))
    result = await mem.load()

    # Yesterday is within 2 days, so full content included
    assert "(truncated)" not in result
    assert "y" * 600 in result


@pytest.mark.asyncio
async def test_date_logs_skipped_when_compact_disabled(tmp_path):
    mem_file = tmp_path / "MEMORY.md"
    mem_file.write_text("base content", encoding="utf-8")
    log_dir = tmp_path / "memory"
    log_dir.mkdir()
    (log_dir / f"{date.today().isoformat()}.md").write_text("should not appear", encoding="utf-8")

    config = MemoryConfig(path=str(mem_file), max_tokens=10000, compact_enabled=False)
    mem = MemorySystem(config)
    result = await mem.load()

    assert "should not appear" not in result


@pytest.mark.asyncio
async def test_date_logs_beyond_7_days_not_loaded(tmp_path):
    """Date logs older than 7 days are outside the range and are never loaded."""
    mem_file = tmp_path / "MEMORY.md"
    mem_file.write_text("", encoding="utf-8")
    log_dir = tmp_path / "memory"
    log_dir.mkdir()

    old_date = date.today() - timedelta(days=8)
    (log_dir / f"{old_date.isoformat()}.md").write_text("ancient log", encoding="utf-8")

    config = MemoryConfig(path=str(mem_file), max_tokens=10000, compact_enabled=True)
    mem = MemorySystem(config)
    result = await mem.load()

    assert "ancient log" not in result


@pytest.mark.asyncio
async def test_date_logs_budget_stops_loading_more(tmp_path):
    """Remaining budget exhausted after today → yesterday is not loaded."""
    mem_file = tmp_path / "MEMORY.md"
    mem_file.write_text("", encoding="utf-8")
    log_dir = tmp_path / "memory"
    log_dir.mkdir()

    today = date.today()
    # 2100 chars → int(2100/3*1.2) = 840 tokens; budget after HEARTBEAT.md is ~930 → fits
    (log_dir / f"{today.isoformat()}.md").write_text("a" * 2100, encoding="utf-8")

    yesterday = today - timedelta(days=1)
    # 300 chars → int(300/3*1.2) = 120 tokens; 840 + 120 = 960 > 930 → should not load
    (log_dir / f"{yesterday.isoformat()}.md").write_text("b" * 300, encoding="utf-8")

    config = MemoryConfig(path=str(mem_file), max_tokens=1000, compact_enabled=True)
    mem = MemorySystem(config)
    result = await mem.load()

    # today's log must be present
    assert "a" * 100 in result
    # yesterday's log must be absent (budget exhausted)
    assert "b" * 100 not in result
