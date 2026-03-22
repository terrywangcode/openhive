"""Tests for MemorySystem compact mechanism (Week 2)."""

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from hive.agent.config import MemoryConfig
from hive.agent.memory import MemorySystem
from hive.agent.providers.base import LLMResponse, TokenUsage


def _response(text: str) -> LLMResponse:
    return LLMResponse(
        text=text, tool_calls=None,
        usage=TokenUsage(input_tokens=10, output_tokens=5),
        stop_reason="stop",
    )


@pytest.mark.asyncio
async def test_maybe_compact_skips_when_disabled(tmp_path):
    mem_file = tmp_path / "MEMORY.md"
    mem_file.write_text("x" * 5000, encoding="utf-8")
    config = MemoryConfig(path=str(mem_file), max_tokens=100, compact_enabled=False)
    mem = MemorySystem(config)
    result = await mem.maybe_compact()
    assert result is False


@pytest.mark.asyncio
async def test_maybe_compact_skips_when_under_threshold(tmp_path):
    mem_file = tmp_path / "MEMORY.md"
    mem_file.write_text("short content", encoding="utf-8")
    config = MemoryConfig(path=str(mem_file), max_tokens=4000, compact_enabled=True)
    mem = MemorySystem(config)
    result = await mem.maybe_compact()
    assert result is False


@pytest.mark.asyncio
async def test_maybe_compact_triggers_and_calls_llm(tmp_path):
    mem_file = tmp_path / "MEMORY.md"
    # Write content that exceeds threshold (max_tokens=10, threshold=0.75 → 7.5 tokens = ~22 chars)
    mem_file.write_text("a" * 300, encoding="utf-8")  # ~100 tokens (300/3)
    config = MemoryConfig(
        path=str(mem_file), max_tokens=50, compact_enabled=True, compact_threshold=0.75
    )

    llm_mock = MagicMock()
    llm_mock.chat = AsyncMock(return_value=_response("## Compacted\n- key fact 1\n- key fact 2"))

    mem = MemorySystem(config, llm_client=llm_mock)
    result = await mem.maybe_compact()

    assert result is True
    llm_mock.chat.assert_called_once()
    # MEMORY.md should now contain the compacted content
    assert "Compacted" in mem_file.read_text(encoding="utf-8")


@pytest.mark.asyncio
async def test_maybe_compact_restores_backup_on_llm_failure(tmp_path):
    mem_file = tmp_path / "MEMORY.md"
    original_content = "a" * 300
    mem_file.write_text(original_content, encoding="utf-8")
    config = MemoryConfig(
        path=str(mem_file), max_tokens=50, compact_enabled=True, compact_threshold=0.75
    )

    llm_mock = MagicMock()
    llm_mock.chat = AsyncMock(side_effect=RuntimeError("LLM unavailable"))

    mem = MemorySystem(config, llm_client=llm_mock)
    await mem.maybe_compact()

    # Original content must be restored
    assert mem_file.read_text(encoding="utf-8") == original_content


@pytest.mark.asyncio
async def test_maybe_compact_creates_backup(tmp_path):
    mem_file = tmp_path / "MEMORY.md"
    mem_file.write_text("a" * 300, encoding="utf-8")
    config = MemoryConfig(
        path=str(mem_file), max_tokens=50, compact_enabled=True, compact_threshold=0.75
    )

    llm_mock = MagicMock()
    llm_mock.chat = AsyncMock(return_value=_response("compacted"))

    mem = MemorySystem(config, llm_client=llm_mock)
    await mem.maybe_compact()

    backup = mem_file.with_suffix(".md.bak")
    assert backup.exists()
    assert "a" * 300 == backup.read_text(encoding="utf-8")
