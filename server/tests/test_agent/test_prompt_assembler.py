"""Tests for PromptAssembler and structured memory layers."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from hive.agent.config import MemoryConfig
from hive.agent.memory import MemorySystem
from hive.agent.prompt_assembler import PromptAssembler


def _make_llm() -> MagicMock:
    llm = MagicMock()
    llm.count_tokens = MagicMock(side_effect=lambda messages: max(len(str(messages[0]["content"])) // 4, 1))
    return llm


@pytest.mark.asyncio
async def test_memory_load_layers_returns_structured_layers(tmp_path: Path):
    project_dir = tmp_path / "project"
    project_dir.mkdir()
    memory_path = project_dir / "MEMORY.md"
    memory_path.write_text("facts", encoding="utf-8")
    (project_dir / "IDENTITY.md").write_text("identity", encoding="utf-8")

    memory = MemorySystem(MemoryConfig(path=str(memory_path), compact_enabled=False), llm_client=_make_llm())
    memory.restore_session_scratch("- Active: inspect runtime context")

    layers = await memory.load_layers()

    assert [layer.name for layer in layers[:3]] == ["identity", "project_memory", "session_scratch"]
    assert all(layer.token_cost >= 0 for layer in layers)


@pytest.mark.asyncio
async def test_prompt_assembler_injects_runtime_context_separately(tmp_path: Path):
    project_dir = tmp_path / "project"
    project_dir.mkdir()
    memory_path = project_dir / "MEMORY.md"
    memory_path.write_text("project memory", encoding="utf-8")
    (project_dir / "IDENTITY.md").write_text("identity", encoding="utf-8")

    llm = _make_llm()
    memory = MemorySystem(MemoryConfig(path=str(memory_path), compact_enabled=False), llm_client=llm)
    assembler = PromptAssembler(llm)

    result = await assembler.assemble(
        role_prompt="You are Keeper.",
        memory_system=memory,
        input_msg="hello",
        sender="Scheduler",
        restored_messages=[{"role": "assistant", "content": "prior"}],
        invocation_source="scheduler",
    )

    assert "## Runtime Context" in result.system_prompt
    assert "Invocation source: scheduler" in result.system_prompt
    assert result.metadata.system_layer_names[0] == "role_prompt"
    assert "runtime_context" in result.metadata.system_layer_names
    assert result.messages[0]["content"] == "prior"
    assert result.messages[-1]["content"] == "[From: Scheduler] hello"
