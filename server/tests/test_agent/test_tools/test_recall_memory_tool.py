from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from hive.agent.scope import AgentScope
from hive.agent.tools.scout_tools import RecallMemoryTool


@pytest.mark.asyncio
async def test_recall_memory_tool_formats_results():
    scope = AgentScope(project_id="proj", agent_id="keeper:proj")
    tool = RecallMemoryTool(scope=scope, session_factory=object())

    fake_results = [
        type("Result", (), {"source_file": "MEMORY.md", "chunk_text": "decision one"})(),
        type("Result", (), {"source_file": "memory/2026-01-01.md", "chunk_text": "old note"})(),
    ]

    with patch.object(tool._search, "search", new=AsyncMock(return_value=fake_results)):
        result = await tool.execute("decision history", top_k=2)

    assert "[MEMORY.md] decision one" in result
    assert "[memory/2026-01-01.md] old note" in result


@pytest.mark.asyncio
async def test_recall_memory_tool_empty_result_message():
    scope = AgentScope(project_id="proj", agent_id="keeper:proj")
    tool = RecallMemoryTool(scope=scope, session_factory=object())

    with patch.object(tool._search, "search", new=AsyncMock(return_value=[])):
        result = await tool.execute("missing", top_k=2)

    assert "No matching long-term memory" in result
