"""Tests for IDENTITY.md Layer 0 memory — issue #43.

IDENTITY.md is a read-only file that:
  - Is always loaded as Layer 0 (prepended before all other memory sections)
  - Is never counted against the token budget (budget deduction starts at Layer 1)
  - Is never compacted (not passed to the LLM compaction prompt)
  - Survives even when MEMORY.md is at or over its token budget
"""

from __future__ import annotations

from pathlib import Path

import pytest

from hive.agent.config import MemoryConfig
from hive.agent.memory import MemorySystem


def _make_memory(tmp_path: Path, *, compact_enabled: bool = True) -> MemorySystem:
    memory_path = tmp_path / "MEMORY.md"
    memory_path.write_text("# Project Memory\n- key fact\n", encoding="utf-8")
    return MemorySystem(
        MemoryConfig(
            path=str(memory_path),
            max_tokens=100,
            compact_enabled=compact_enabled,
        )
    )


# ---------------------------------------------------------------------------
# #43-a — memory.load() includes IDENTITY.md as Layer 0
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_identity_md_included_when_present(tmp_path):
    """When IDENTITY.md exists, its content appears first in the loaded context."""
    mem = _make_memory(tmp_path)
    (tmp_path / "IDENTITY.md").write_text("# Identity\nI am Keeper for Xiaomi Auto.", encoding="utf-8")

    context = await mem.load()

    assert "Agent Identity" in context or "IDENTITY" in context.upper(), (
        "Expected IDENTITY.md section header in loaded context"
    )
    assert "Xiaomi Auto" in context, "Expected IDENTITY.md content in loaded context"


@pytest.mark.asyncio
async def test_identity_md_appears_before_memory_md(tmp_path):
    """IDENTITY.md content must precede MEMORY.md content in the context string."""
    mem = _make_memory(tmp_path)
    (tmp_path / "IDENTITY.md").write_text("IDENTITY_CONTENT", encoding="utf-8")

    context = await mem.load()

    identity_pos = context.find("IDENTITY_CONTENT")
    memory_pos = context.find("key fact")
    assert identity_pos != -1, "IDENTITY.md content missing from context"
    assert memory_pos != -1, "MEMORY.md content missing from context"
    assert identity_pos < memory_pos, (
        "IDENTITY.md must appear before MEMORY.md (Layer 0 before Layer 1)"
    )


@pytest.mark.asyncio
async def test_identity_md_not_counted_against_token_budget(tmp_path):
    """IDENTITY.md does not reduce the token budget available to MEMORY.md."""
    # Set a very tight budget — MEMORY.md content must still appear
    memory_path = tmp_path / "MEMORY.md"
    memory_path.write_text("MEMORY_FACT", encoding="utf-8")
    mem = MemorySystem(MemoryConfig(path=str(memory_path), max_tokens=5))  # tiny budget

    # IDENTITY.md is large — if it counted against budget, MEMORY.md would be dropped
    (tmp_path / "IDENTITY.md").write_text(
        "IDENTITY_CONTENT " * 50,  # much larger than budget
        encoding="utf-8",
    )

    context = await mem.load()

    assert "MEMORY_FACT" in context, (
        "MEMORY.md content must still appear when IDENTITY.md is large (it must not consume budget)"
    )


@pytest.mark.asyncio
async def test_identity_md_absent_no_error(tmp_path):
    """When IDENTITY.md does not exist, load() succeeds without error."""
    mem = _make_memory(tmp_path)
    # No IDENTITY.md written

    context = await mem.load()

    assert "key fact" in context, "MEMORY.md must still load when IDENTITY.md is absent"


@pytest.mark.asyncio
async def test_identity_md_loaded_even_when_budget_exhausted(tmp_path):
    """IDENTITY.md appears even when MEMORY.md fills the entire token budget."""
    big_memory = "X" * 600  # > 100 tokens at len//3
    memory_path = tmp_path / "MEMORY.md"
    memory_path.write_text(big_memory, encoding="utf-8")
    mem = MemorySystem(MemoryConfig(path=str(memory_path), max_tokens=100))

    (tmp_path / "IDENTITY.md").write_text("IDENTITY_SURVIVES", encoding="utf-8")

    context = await mem.load()

    assert "IDENTITY_SURVIVES" in context, (
        "IDENTITY.md must appear even when token budget is exhausted"
    )
