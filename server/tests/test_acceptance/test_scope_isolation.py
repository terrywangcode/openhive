"""Scope isolation tests — dedicated boundary tests for ScopedDB and tool scope.

These tests verify that tools respect scope boundaries:
- ScopedDB rejects cross-project queries
- ScopedDB rejects cross-group queries for Scout tools
- Scout tools cannot access other group's data
- Keeper tools are scoped to project
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from hive.agent.scope import AgentScope
from hive.agent.tools.scout_tools import SendMessageTool, WriteFeedbackTool

from .conftest import StatefulDBMock, text_response


# ---------------------------------------------------------------------------
# Scope boundary tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
class TestScopedDBIsolation:
    """ScopedDB-level scope enforcement."""

    async def test_scoped_db_rejects_cross_project_query(self):
        """StatefulDBMock only returns rows matching the scope's project_id."""
        scope_a = AgentScope(project_id="project_a", agent_id="keeper:project_a")
        db_a = StatefulDBMock(scope_a)

        # Insert a row for project_a
        await db_a.insert("feedback_queue", raw_content="feedback A")

        # Create a different scope (project_b) and try to query
        scope_b = AgentScope(project_id="project_b", agent_id="keeper:project_b")
        db_b = StatefulDBMock(scope_b)

        # project_b's DB has no rows
        rows = await db_b.query("feedback_queue")
        assert len(rows) == 0

        # project_a's DB has the row
        rows = await db_a.query("feedback_queue")
        assert len(rows) == 1

    async def test_scoped_db_rejects_cross_group_query(self):
        """StatefulDBMock respects group-level isolation."""
        scope_g1 = AgentScope(project_id="p1", group_id="g1", agent_id="scout:p1:g1")
        scope_g2 = AgentScope(project_id="p1", group_id="g2", agent_id="scout:p1:g2")

        db_g1 = StatefulDBMock(scope_g1)
        db_g2 = StatefulDBMock(scope_g2)

        await db_g1.insert("feedback_queue", raw_content="from g1", group_id="g1")
        await db_g2.insert("feedback_queue", raw_content="from g2", group_id="g2")

        # Each DB only sees its own rows
        rows_g1 = await db_g1.query("feedback_queue", group_id="g1")
        rows_g2 = await db_g2.query("feedback_queue", group_id="g2")
        assert len(rows_g1) == 1
        assert rows_g1[0]["raw_content"] == "from g1"
        assert len(rows_g2) == 1
        assert rows_g2[0]["raw_content"] == "from g2"

        # Cross-group filter returns empty
        cross = await db_g1.query("feedback_queue", group_id="g2")
        assert len(cross) == 0


@pytest.mark.asyncio
class TestToolScopeIsolation:
    """Tool-level scope enforcement."""

    async def test_scout_tool_cannot_access_other_group(self):
        """WriteFeedbackTool uses scope.group_id, not arbitrary group."""
        scope = AgentScope(project_id="p1", group_id="g1", agent_id="scout:p1:g1")
        tool = WriteFeedbackTool(scope=scope)
        tool.db = StatefulDBMock(scope)

        await tool.execute(raw_content="test feedback")

        rows = tool.db.tables["feedback_queue"]
        assert len(rows) == 1
        assert rows[0]["group_id"] == "g1"

    async def test_keeper_tool_scoped_to_project(self):
        """Keeper scope has no group_id — operates at project level."""
        scope = AgentScope(project_id="test_proj", agent_id="keeper:test_proj")
        assert scope.group_id is None
        assert scope.project_id == "test_proj"

    async def test_send_message_requires_group_id(self):
        """SendMessageTool errors when scope has no group_id."""
        scope = AgentScope(project_id="p1", agent_id="keeper:p1")
        tool = SendMessageTool(scope=scope, feishu_client=None)

        result = await tool.execute(text="should fail")
        assert "error" in result.lower() or "no group_id" in result.lower()


@pytest.mark.asyncio
class TestAgentScopeProperties:
    """Agent scope property tests."""

    async def test_scout_scope_includes_group_id(self, agent_factory):
        agent, _ = agent_factory(
            role="scout", project_id="p1", group_id="g1",
            llm_script=[text_response("ok")],
        )
        assert agent.scope.group_id == "g1"
        assert agent.scope.project_id == "p1"

    async def test_keeper_scope_has_no_group(self, agent_factory):
        agent, _ = agent_factory(
            role="keeper", project_id="p1",
            llm_script=[text_response("ok")],
        )
        assert agent.scope.group_id is None

    async def test_queen_is_platform_level(self, agent_factory):
        agent, _ = agent_factory(
            role="queen", project_id="__platform__",
            llm_script=[text_response("ok")],
        )
        assert agent.scope.is_platform_level

    async def test_two_scouts_have_different_memory_paths(self, agent_factory):
        """Each Scout must write to its own group memory directory."""
        a, _ = agent_factory(
            role="scout", project_id="p1", group_id="g1",
            llm_script=[text_response("ok")],
        )
        b, _ = agent_factory(
            role="scout", project_id="p1", group_id="g2",
            llm_script=[text_response("ok")],
        )

        assert a.scope.memory_path != b.scope.memory_path
        assert "g1" in str(a.scope.memory_path)
        assert "g2" in str(b.scope.memory_path)
