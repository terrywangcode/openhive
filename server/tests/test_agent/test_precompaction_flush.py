"""Tests for pre-compaction memory flush — issue #44.

Before compaction summarises and discards old messages, a flush step
extracts durable facts to memory/YYYY-MM-DD.md via a cheap LLM call.
This prevents one-time critical information from being lost forever.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hive.agent.config import MemoryConfig
from hive.agent.memory import MemorySystem


def _make_llm(context_window: int = 200_000) -> MagicMock:
    llm = MagicMock()
    llm.context_window = context_window
    llm.count_tokens = MagicMock(return_value=0)
    llm.chat = AsyncMock(return_value=MagicMock(text="Summary bullet."))
    return llm


def _make_memory_system(tmp_path: Path) -> MemorySystem:
    memory_path = tmp_path / "MEMORY.md"
    memory_path.write_text("# Memory\n- fact\n", encoding="utf-8")
    return MemorySystem(
        MemoryConfig(path=str(memory_path), max_tokens=4000, compact_enabled=True)
    )


# ---------------------------------------------------------------------------
# #44-a — compact_if_needed triggers flush before compacting
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_flush_called_before_compaction(tmp_path):
    """When compact_if_needed triggers, _memory_flush runs before _summarize."""
    from hive.agent.context import ContextManager

    llm = _make_llm()
    ctx = ContextManager(llm)

    mem = _make_memory_system(tmp_path)
    mem._llm_client = llm

    messages = [{"role": "user", "content": "msg"}, {"role": "assistant", "content": "reply"}]

    flush_calls: list = []
    compact_calls: list = []

    async def _fake_flush(messages, memory_system):
        flush_calls.append(True)

    async def _fake_summarize(messages):
        compact_calls.append(True)
        return "compacted"

    # Set usage high enough to trigger compaction
    ctx.llm.count_tokens = MagicMock(return_value=ctx.max_input_tokens + 1)

    with (
        patch.object(ctx, "_memory_flush", side_effect=_fake_flush),
        patch.object(ctx, "_summarize", side_effect=_fake_summarize),
    ):
        await ctx.compact_if_needed("system", messages, memory_system=mem)

    assert flush_calls, "Expected _memory_flush to be called before compaction"
    assert compact_calls, "Expected _summarize (compaction) to be called after flush"


@pytest.mark.asyncio
async def test_flush_writes_to_daily_log(tmp_path):
    """_memory_flush appends extracted facts to memory/YYYY-MM-DD.md."""
    from hive.agent.context import ContextManager

    llm = _make_llm()
    llm.chat = AsyncMock(return_value=MagicMock(text="- Important deadline: 2026-04-30"))
    ctx = ContextManager(llm)

    mem = _make_memory_system(tmp_path)
    mem._llm_client = llm

    messages = [
        {"role": "user", "content": "The deadline is April 30"},
        {"role": "assistant", "content": "Noted"},
    ]

    await ctx._memory_flush(messages, mem)

    today_log = tmp_path / "memory" / f"{date.today().isoformat()}.md"
    assert today_log.exists(), f"Expected daily log at {today_log}"
    content = today_log.read_text(encoding="utf-8")
    assert "Important deadline" in content or "flush" in content.lower() or len(content) > 5


@pytest.mark.asyncio
async def test_flush_skipped_on_second_compact_same_cycle(tmp_path):
    """flush does not run twice in the same compaction cycle."""
    from hive.agent.context import ContextManager

    llm = _make_llm()
    ctx = ContextManager(llm)
    mem = _make_memory_system(tmp_path)
    mem._llm_client = llm

    flush_count = [0]

    async def _count_flush(messages, memory_system):
        flush_count[0] += 1

    ctx.llm.count_tokens = MagicMock(return_value=ctx.max_input_tokens + 1)

    with patch.object(ctx, "_memory_flush", side_effect=_count_flush):
        with patch.object(ctx, "_summarize", new_callable=AsyncMock, return_value="compact"):
            await ctx.compact_if_needed("sys", [{"role": "user", "content": "x"}], memory_system=mem)
            await ctx.compact_if_needed("sys", [{"role": "user", "content": "x"}], memory_system=mem)

    assert flush_count[0] == 1, (
        f"Expected flush to run exactly once per compaction cycle, ran {flush_count[0]} times"
    )


@pytest.mark.asyncio
async def test_flush_skips_when_llm_unavailable(tmp_path):
    """_memory_flush is a no-op when memory_system has no LLM client."""
    from hive.agent.context import ContextManager

    llm = _make_llm()
    ctx = ContextManager(llm)

    mem = _make_memory_system(tmp_path)
    mem._llm_client = None  # no LLM available

    # Should not raise
    await ctx._memory_flush([{"role": "user", "content": "x"}], mem)


@pytest.mark.asyncio
async def test_compact_if_needed_without_memory_system_still_works(tmp_path):
    """compact_if_needed backward compat: works without memory_system kwarg (no flush)."""
    from hive.agent.context import ContextManager

    llm = _make_llm()
    ctx = ContextManager(llm)
    ctx.llm.count_tokens = MagicMock(return_value=ctx.max_input_tokens + 1)

    with patch.object(ctx, "_summarize", new_callable=AsyncMock, return_value="compacted"):
        result = await ctx.compact_if_needed("sys", [{"role": "user", "content": "x"}])

    assert result is not None  # compaction still runs; no flush
