"""Tests for MemorySystem — file read/write and layered loading."""

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from hive.agent.config import MemoryConfig
from hive.agent.memory import MemorySystem
from hive.agent.providers.base import LLMResponse, TokenUsage


def _make_config(path: str, compact: bool = False) -> MemoryConfig:
    return MemoryConfig(
        path=path, max_tokens=1000, compact_enabled=compact, compact_threshold=0.75
    )


def _make_response(text: str = "reply") -> LLMResponse:
    return LLMResponse(
        text=text,
        tool_calls=None,
        usage=TokenUsage(input_tokens=10, output_tokens=5),
        stop_reason="stop",
    )


@pytest.mark.asyncio
async def test_load_returns_empty_when_no_files(tmp_path):
    config = _make_config(str(tmp_path / "MEMORY.md"))
    mem = MemorySystem(config)
    result = await mem.load()
    assert result == ""


@pytest.mark.asyncio
async def test_load_reads_memory_md(tmp_path):
    mem_file = tmp_path / "MEMORY.md"
    mem_file.write_text("## Project Memory\nsome content", encoding="utf-8")

    config = _make_config(str(mem_file))
    mem = MemorySystem(config)
    result = await mem.load()

    assert "some content" in result


@pytest.mark.asyncio
async def test_compact_disabled_skips_role_files(tmp_path):
    (tmp_path / "MEMORY.md").write_text("main memory", encoding="utf-8")
    (tmp_path / "SCOUTS_REGISTRY.md").write_text("scout registry", encoding="utf-8")

    config = _make_config(str(tmp_path / "MEMORY.md"), compact=False)
    mem = MemorySystem(config)
    result = await mem.load()

    assert "scout registry" not in result


@pytest.mark.asyncio
async def test_compact_enabled_loads_role_files(tmp_path):
    (tmp_path / "MEMORY.md").write_text("main memory", encoding="utf-8")
    (tmp_path / "SCOUTS_REGISTRY.md").write_text("scout registry", encoding="utf-8")

    config = _make_config(str(tmp_path / "MEMORY.md"), compact=True)
    mem = MemorySystem(config)
    result = await mem.load()

    assert "scout registry" in result


@pytest.mark.asyncio
async def test_maybe_save_writes_date_log_for_keeper(tmp_path):
    mem_file = tmp_path / "MEMORY.md"
    mem_file.write_text("", encoding="utf-8")

    config = _make_config(str(mem_file), compact=True)
    mem = MemorySystem(config)

    resp = _make_response("The answer is 42")
    await mem.maybe_save("What is the answer?", resp, [])

    from datetime import date

    log_file = tmp_path / "memory" / f"{date.today().isoformat()}.md"
    assert log_file.exists()
    content = log_file.read_text(encoding="utf-8")
    assert "What is the answer?" in content


@pytest.mark.asyncio
async def test_maybe_save_noop_for_scout(tmp_path):
    mem_file = tmp_path / "MEMORY.md"
    mem_file.write_text("", encoding="utf-8")

    config = _make_config(str(mem_file), compact=False)
    mem = MemorySystem(config)

    resp = _make_response()
    await mem.maybe_save("hello", resp, [])

    memory_dir = tmp_path / "memory"
    assert not memory_dir.exists()


@pytest.mark.asyncio
async def test_save_on_release_does_not_raise(tmp_path):
    config = _make_config(str(tmp_path / "MEMORY.md"))
    mem = MemorySystem(config)
    await mem.save_on_release()  # should not raise


@pytest.mark.asyncio
async def test_maybe_compact_returns_false_when_disabled(tmp_path):
    config = _make_config(str(tmp_path / "MEMORY.md"), compact=False)
    mem = MemorySystem(config)
    result = await mem.maybe_compact()
    assert result is False


@pytest.mark.asyncio
async def test_global_md_loaded_when_budget_allows(tmp_path):
    project_dir = tmp_path / "projects" / "test_proj"
    project_dir.mkdir(parents=True)
    global_path = tmp_path / "projects" / "GLOBAL.md"
    global_path.write_text("global knowledge here", encoding="utf-8")

    mem_file = project_dir / "MEMORY.md"
    mem_file.write_text("project mem", encoding="utf-8")

    config = _make_config(str(mem_file), compact=False)
    # Override max_tokens to be large so GLOBAL.md gets loaded
    config = MemoryConfig(
        path=str(mem_file), max_tokens=10000, compact_enabled=False
    )
    mem = MemorySystem(config)
    result = await mem.load()

    assert "global knowledge here" in result
