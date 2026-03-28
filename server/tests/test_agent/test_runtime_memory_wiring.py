"""Regression: runtime.py must pass memory_system to compact_if_needed.

Without this, the pre-compaction flush added in #44 never fires during
real agent loops because compact_if_needed receives memory_system=None.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hive.agent.config import AgentConfig, LLMConfig, MemoryConfig
from hive.agent.runtime import HiveAgent
from hive.agent.scope import AgentScope


def _make_config(tmp_path: Path) -> AgentConfig:
    (tmp_path / "MEMORY.md").write_text("# Memory\n", encoding="utf-8")
    return AgentConfig(
        agent_id="keeper:wiring_test",
        role="keeper",
        system_prompt="Test keeper",
        scope=AgentScope(project_id="proj_wiring", agent_id="keeper:wiring_test"),
        memory_config=MemoryConfig(path=str(tmp_path / "MEMORY.md")),
        llm=LLMConfig(model="qwen3-max"),
        tools=[],
    )


@pytest.mark.asyncio
async def test_runtime_passes_memory_system_to_compact_if_needed(tmp_path):
    """HiveAgent.run() must pass memory_system=self.memory to compact_if_needed."""
    config = _make_config(tmp_path)

    llm_resp = MagicMock()
    llm_resp.text = "Done"
    llm_resp.tool_calls = []
    llm_resp.usage = MagicMock(input_tokens=10, output_tokens=5)

    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(return_value=llm_resp)
    mock_llm.context_window = 200_000
    mock_llm.count_tokens = MagicMock(return_value=10)

    compact_kwargs: list[dict] = []

    async def _fake_compact(system_prompt, messages, threshold=0.75, memory_system=None):
        compact_kwargs.append({"memory_system": memory_system})
        return messages

    with patch("hive.agent.llm.create_provider", return_value=mock_llm):
        agent = HiveAgent(config)
        agent.context_mgr.compact_if_needed = _fake_compact
        await agent.run("hello", sender="Test")

    assert compact_kwargs, "compact_if_needed was not called"
    assert compact_kwargs[0]["memory_system"] is not None, (
        "compact_if_needed called without memory_system — pre-compaction flush (#44) will never fire"
    )
    assert compact_kwargs[0]["memory_system"] is agent.memory, (
        "memory_system must be the agent's own MemorySystem instance"
    )
