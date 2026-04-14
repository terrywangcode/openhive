"""Regression tests for session_factory DI chain: Issue #23.

Verifies that session_factory is threaded from LocalAgentPool → HiveAgent →
ToolRegistry → each tool so that keeper DB tools do not raise RuntimeError.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock

import pytest

from hive.agent.config import AgentConfig, LLMConfig, MemoryConfig
from hive.agent.runtime import HiveAgent
from hive.agent.scope import AgentScope
from hive.agent.tools.keeper_tools import (
    ApproveChangeTool,
    CreateScoutTool,
    ProposeFeedbackChangesTool,
    QueryDataTool,
)
from hive.agent.tools.registry import ToolRegistry
from hive.governance.change_control import ChangeReviewResult

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _scope(project_id: str = "test_proj") -> AgentScope:
    return AgentScope(project_id=project_id, agent_id=f"keeper:{project_id}")


def _fake_session_factory():
    """Async context-manager factory returning a mock session."""
    mock_session = AsyncMock()

    @asynccontextmanager
    async def factory():
        yield mock_session

    return factory


# ---------------------------------------------------------------------------
# Regression: tools receive session_factory=None when not wired (old behavior)
# ---------------------------------------------------------------------------


def test_tool_registry_without_session_factory_gives_tools_none():
    """ToolRegistry created without session_factory → tools.db._session_factory is None."""
    scope = _scope()
    registry = ToolRegistry(
        tool_names=["create_scout", "query_data"],
        scope=scope,
        # session_factory intentionally omitted — old behavior
    )

    create_tool = registry._tools.get("create_scout")
    query_tool = registry._tools.get("query_data")
    assert create_tool is not None
    assert query_tool is not None

    # ScopedDB should have no session_factory wired
    assert create_tool.db._session_factory is None  # type: ignore[union-attr]
    assert query_tool.db._session_factory is None  # type: ignore[union-attr]


# ---------------------------------------------------------------------------
# Fix: session_factory propagates from ToolRegistry → tool
# ---------------------------------------------------------------------------


def test_tool_registry_with_session_factory_wires_tools():
    """ToolRegistry created with session_factory → tools.db._session_factory is set."""
    scope = _scope()
    factory = _fake_session_factory()

    registry = ToolRegistry(
        tool_names=["create_scout", "query_data", "approve_change", "propose_feedback_changes"],
        scope=scope,
        session_factory=factory,
    )

    for name in ("create_scout", "query_data", "approve_change", "propose_feedback_changes"):
        tool = registry._tools.get(name)
        assert tool is not None, f"Tool {name!r} not found in registry"
        assert tool.db._session_factory is factory, (  # type: ignore[union-attr]
            f"Tool {name!r}.db._session_factory not wired"
        )


# ---------------------------------------------------------------------------
# Fix: HiveAgent passes session_factory to ToolRegistry
# ---------------------------------------------------------------------------


def test_hive_agent_threads_session_factory_to_registry(tmp_path):
    """HiveAgent(session_factory=...) → ToolRegistry → tool gets session_factory."""
    (tmp_path / "MEMORY.md").write_text("", encoding="utf-8")
    config = AgentConfig(
        agent_id="keeper:test",
        role="keeper",
        system_prompt="Test keeper",
        scope=_scope(),
        memory_config=MemoryConfig(path=str(tmp_path / "MEMORY.md")),
        llm=LLMConfig(model="qwen3-max"),
        tools=["create_scout", "query_data"],
    )
    factory = _fake_session_factory()
    agent = HiveAgent(config, session_factory=factory)

    assert agent.tools is not None
    create_tool = agent.tools._tools.get("create_scout")
    assert create_tool is not None
    assert create_tool.db._session_factory is factory  # type: ignore[union-attr]


# ---------------------------------------------------------------------------
# Integration: create_scout tool calls db.insert without RuntimeError
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_create_scout_db_insert_succeeds_with_wired_factory(tmp_path):
    """create_scout.execute() reaches db.insert without raising RuntimeError."""
    scope = _scope()
    factory = _fake_session_factory()

    tool = CreateScoutTool(scope=scope, session_factory=factory, workspace=tmp_path)
    # Patch at the ScopedDB level so no real DB is needed
    tool.db.insert = AsyncMock(return_value={})
    tool.db.get_by_id = AsyncMock(return_value=None)
    # query("groups", chat_id=...) → no existing group; query("project_channels") → one channel
    tool.db.query = AsyncMock(side_effect=lambda table, **_: [] if table == "groups" else [{"id": "ch_default"}])

    result = await tool.execute(
        group_id="oc_123",
        group_name="Test Group",
        group_type="internal",
        role_description="Group assistant for testing.",
    )

    # create_scout inserts both a groups row and an agents row
    assert tool.db.insert.await_count == 2
    tables = [c.args[0] for c in tool.db.insert.call_args_list]
    assert "groups" in tables
    assert "agents" in tables
    assert "Group" in result or "created" in result.lower()


@pytest.mark.asyncio
async def test_create_scout_return_includes_bot_invite_instructions(tmp_path):
    """Regression #39-b: create_scout return message includes bot-invite step.

    After Scout is created, the PM must know which bot to invite to the Feishu
    group and the group's chat_id.  The return message must include the channel's
    feishu_app_id and the group_id (chat_id).
    """
    scope = _scope()
    factory = _fake_session_factory()

    tool = CreateScoutTool(scope=scope, session_factory=factory, workspace=tmp_path)
    tool.db.insert = AsyncMock(return_value={})
    tool.db.get_by_id = AsyncMock(return_value=None)
    # Return channel with feishu_app_id so the tool can include it in the reply
    tool.db.query = AsyncMock(
        side_effect=lambda table, **_: (
            []
            if table == "groups"
            else []
            if table == "agents"
            else [{"id": "ch_x", "feishu_app_id": "cli_testapp123"}]
        )
    )

    result = await tool.execute(
        group_id="oc_grptest",
        group_name="Invite Test Group",
        group_type="internal",
        role_description="Test scout.",
    )

    assert "cli_testapp123" in result, f"Expected feishu_app_id 'cli_testapp123' in return message, got: {result!r}"
    assert "oc_grptest" in result or "invite" in result.lower(), (
        f"Expected group chat_id or invite instructions in return message, got: {result!r}"
    )


@pytest.mark.asyncio
async def test_query_data_feedback_count_with_wired_factory():
    """query_data tool runs without RuntimeError when session_factory is wired."""
    scope = _scope()
    factory = _fake_session_factory()

    tool = QueryDataTool(scope=scope, session_factory=factory)
    tool.db.query = AsyncMock(return_value=[{"processed": True}, {"processed": False}])

    result = await tool.execute(query_type="feedback_count")

    assert "2" in result or "Total" in result


@pytest.mark.asyncio
async def test_approve_change_with_wired_factory():
    """approve_change tool runs without RuntimeError when session_factory is wired."""
    scope = _scope()
    factory = _fake_session_factory()

    tool = ApproveChangeTool(scope=scope, session_factory=factory)
    tool._review_service.review_change = AsyncMock(
        return_value=ChangeReviewResult(
            change_id=42,
            status="applied",
            message="Change #42 approved and applied.",
            commit_hash="abc1234",
            affected_paths=("config.yaml",),
        )
    )

    result = await tool.execute(change_id=42, approved=True, comment="LGTM")

    tool._review_service.review_change.assert_awaited_once()
    assert "42" in result
    assert "approved" in result.lower() or "applied" in result.lower()


@pytest.mark.asyncio
async def test_propose_feedback_changes_with_wired_factory():
    """propose_feedback_changes tool runs without RuntimeError when session_factory is wired."""
    scope = _scope()
    factory = _fake_session_factory()

    tool = ProposeFeedbackChangesTool(scope=scope, session_factory=factory)
    tool.db.query = AsyncMock(return_value=[])
    tool.db.insert = AsyncMock(return_value={})
    tool.db.update_one = AsyncMock(return_value=None)

    result = await tool.execute()

    assert result == "No feedback available for proposal analysis."
    tool.db.insert.assert_not_awaited()
