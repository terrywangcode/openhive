"""Tests for compaction prompt hardening — issue #45.

Both compaction prompts must instruct the LLM to preserve:
  - Agent identity traits (personality, style preferences)
  - All opaque identifiers exactly as written (IDs, hashes, paths, URLs)
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock
from pathlib import Path

import pytest


# ---------------------------------------------------------------------------
# #45-a — _compact_memory_md preserves identity + identifiers
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_compact_memory_md_prompt_preserves_identity(tmp_path):
    """_compact_memory_md system prompt must mention identity/personality preservation."""
    from hive.agent.config import MemoryConfig
    from hive.agent.memory import MemorySystem

    memory_path = tmp_path / "MEMORY.md"
    memory_path.write_text("# Memory\n" + "fact\n" * 200, encoding="utf-8")
    mem = MemorySystem(MemoryConfig(path=str(memory_path), max_tokens=100, compact_enabled=True))

    captured_prompt: list[str] = []
    mock_resp = MagicMock()
    mock_resp.text = "- compacted fact"

    async def _fake_chat(messages, **kwargs):
        captured_prompt.append(messages[0]["content"])
        return mock_resp

    mock_llm = MagicMock()
    mock_llm.chat = _fake_chat
    mem._llm_client = mock_llm

    await mem._compact_memory_md(memory_path.read_text())

    assert captured_prompt, "_compact_memory_md did not call LLM"
    system_prompt = captured_prompt[0].lower()
    assert "identity" in system_prompt or "personality" in system_prompt, (
        "Compaction prompt must mention identity/personality preservation"
    )
    assert "identifier" in system_prompt or "project id" in system_prompt or "exactly" in system_prompt, (
        "Compaction prompt must mention identifier preservation"
    )


# ---------------------------------------------------------------------------
# #45-b — _summarize (conversation compaction) preserves identity + identifiers
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_summarize_prompt_preserves_identity():
    """_summarize system prompt must mention identity and identifier preservation."""
    from hive.agent.context import ContextManager

    captured_prompt: list[str] = []
    mock_resp = MagicMock()
    mock_resp.text = "- summary"

    async def _fake_chat(messages, **kwargs):
        captured_prompt.append(messages[0]["content"])
        return mock_resp

    mock_llm = MagicMock()
    mock_llm.chat = _fake_chat
    mock_llm.context_window = 200_000
    mock_llm.count_tokens = MagicMock(return_value=0)

    ctx = ContextManager(mock_llm)
    await ctx._summarize([{"role": "user", "content": "hello"}, {"role": "assistant", "content": "hi"}])

    assert captured_prompt, "_summarize did not call LLM"
    system_prompt = captured_prompt[0].lower()
    assert "identity" in system_prompt or "personality" in system_prompt or "style" in system_prompt, (
        "_summarize prompt must mention identity/style preservation"
    )
    assert "identifier" in system_prompt or "exactly" in system_prompt or "id" in system_prompt, (
        "_summarize prompt must mention identifier preservation"
    )
