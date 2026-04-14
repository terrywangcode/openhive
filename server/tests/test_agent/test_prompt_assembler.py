"""Tests for PromptAssembler and structured memory layers."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from hive.agent.config import MemoryConfig
from hive.agent.memory import MemorySystem
from hive.agent.memory_search import MemorySearchResult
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


@pytest.mark.asyncio
async def test_prompt_assembler_injects_retrieved_memory_when_relevant(tmp_path: Path):
    project_dir = tmp_path / "projects" / "proj_mem"
    project_dir.mkdir(parents=True)
    memory_path = project_dir / "MEMORY.md"
    memory_path.write_text("project memory", encoding="utf-8")

    llm = _make_llm()
    memory = MemorySystem(MemoryConfig(path=str(memory_path), compact_enabled=False), llm_client=llm)
    scope = MagicMock()
    scope.group_id = None
    scope.project_id = "proj_mem"
    memory._scope = scope
    memory._session_factory = object()
    memory.search_relevant_memory = AsyncMock(
        return_value=[
            MemorySearchResult(
                source_file="memory/2026-04-14.md",
                chunk_text="Issue #342 already triaged as a P1 bug in the skill-system thread.",
                score=0.91,
            ),
            MemorySearchResult(
                source_file="MEMORY.md",
                chunk_text="OpenHive supports Feishu natively and tracks Slack as roadmap work.",
                score=0.75,
            ),
        ]
    )
    assembler = PromptAssembler(llm)

    result = await assembler.assemble(
        role_prompt="You are Keeper.",
        memory_system=memory,
        input_msg="What happened with Issue #342 last week?",
        sender="Scheduler",
        invocation_source="scheduler",
    )

    assert "## Retrieved Memory" in result.system_prompt
    assert "[memory/2026-04-14.md] Issue #342 already triaged" in result.system_prompt
    assert result.metadata.auto_recall_fired is True
    assert result.metadata.auto_recall_sources == ["memory/2026-04-14.md", "MEMORY.md"]
    assert result.metadata.auto_recall_query == "What happened with Issue #342 last week?"
    assert "retrieved_memory" in result.metadata.memory_layer_names


@pytest.mark.asyncio
async def test_prompt_assembler_skips_retrieved_memory_when_score_is_too_low(tmp_path: Path):
    project_dir = tmp_path / "projects" / "proj_mem"
    project_dir.mkdir(parents=True)
    memory_path = project_dir / "MEMORY.md"
    memory_path.write_text("project memory", encoding="utf-8")

    llm = _make_llm()
    memory = MemorySystem(MemoryConfig(path=str(memory_path), compact_enabled=False), llm_client=llm)
    scope = MagicMock()
    scope.group_id = None
    scope.project_id = "proj_mem"
    memory._scope = scope
    memory._session_factory = object()
    memory.search_relevant_memory = AsyncMock(
        return_value=[
            MemorySearchResult(
                source_file="memory/2026-04-14.md",
                chunk_text="thin match",
                score=0.2,
            )
        ]
    )
    assembler = PromptAssembler(llm)

    result = await assembler.assemble(
        role_prompt="You are Keeper.",
        memory_system=memory,
        input_msg="Issue #342",
        sender="Scheduler",
        invocation_source="scheduler",
    )

    assert "## Retrieved Memory" not in result.system_prompt
    assert result.metadata.auto_recall_fired is False
    assert result.metadata.auto_recall_sources == []


@pytest.mark.asyncio
async def test_prompt_assembler_skips_retrieved_memory_when_memory_budget_is_full(tmp_path: Path):
    project_dir = tmp_path / "projects" / "proj_mem"
    project_dir.mkdir(parents=True)
    memory_path = project_dir / "MEMORY.md"
    memory_path.write_text("dense memory " * 40, encoding="utf-8")

    llm = _make_llm()
    memory = MemorySystem(
        MemoryConfig(path=str(memory_path), max_tokens=20, compact_enabled=False),
        llm_client=llm,
    )
    scope = MagicMock()
    scope.group_id = None
    scope.project_id = "proj_mem"
    memory._scope = scope
    memory._session_factory = object()
    memory.search_relevant_memory = AsyncMock(
        return_value=[
            MemorySearchResult(
                source_file="memory/2026-04-14.md",
                chunk_text="Issue #342 already triaged and linked to the skill-path fix.",
                score=0.91,
            )
        ]
    )
    assembler = PromptAssembler(llm)

    result = await assembler.assemble(
        role_prompt="You are Keeper.",
        memory_system=memory,
        input_msg="Issue #342 status?",
        sender="Scheduler",
        invocation_source="scheduler",
    )

    assert "## Retrieved Memory" not in result.system_prompt
    assert result.metadata.auto_recall_fired is False
