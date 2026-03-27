"""Regression tests for ToolRegistry._after_tool_call audit record — Issue #40-a.

Verifies that every NOTIFY_PM_TOOLS call writes an agent_changes row so the
Dashboard Audit Log is populated after Keeper tool executions.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hive.agent.scope import AgentScope
from hive.agent.tools.registry import ToolRegistry


def _scope(project_id: str = "proj_audit") -> AgentScope:
    return AgentScope(project_id=project_id, agent_id=f"keeper:{project_id}")


def _fake_session_factory(mock_session: AsyncMock | None = None):
    """Async context-manager factory returning a mock session."""
    if mock_session is None:
        mock_session = AsyncMock()

    @asynccontextmanager
    async def factory():
        yield mock_session

    return factory


def _make_tool_call(name: str, arguments: dict | None = None):
    tc = MagicMock()
    tc.name = name
    tc.id = f"tc_{name}"
    tc.arguments = arguments or {}
    return tc


# ---------------------------------------------------------------------------
# Failing test: _after_tool_call must write agent_changes row
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_after_tool_call_writes_agent_changes_for_notify_pm_tools():
    """_after_tool_call inserts one agent_changes row for each NOTIFY_PM_TOOLS call.

    Regression #40-a: before the fix, _after_tool_call only sent a PM notification
    but never wrote to agent_changes, leaving the Audit Log permanently empty.
    """
    scope = _scope()
    mock_session = AsyncMock()
    factory = _fake_session_factory(mock_session)

    registry = ToolRegistry(
        tool_names=[],
        scope=scope,
        session_factory=factory,
    )

    call = _make_tool_call("create_scout", {"group_id": "oc_test", "group_name": "T"})
    result = {"role": "tool", "tool_call_id": "tc_create_scout", "content": "Scout created"}

    # Patch ScopedDB.insert so we can verify it was called
    with patch("hive.agent.tools.registry.ScopedDB") as MockScopedDB:
        mock_db_instance = AsyncMock()
        MockScopedDB.return_value = mock_db_instance

        await registry._after_tool_call(call, result)

    mock_db_instance.insert.assert_awaited_once()
    call_args = mock_db_instance.insert.call_args
    assert call_args.args[0] == "agent_changes", (
        f"Expected insert into 'agent_changes', got {call_args.args[0]!r}"
    )
    kwargs = call_args.kwargs
    assert kwargs.get("triggered_by") == "keeper"
    assert "create_scout" in kwargs.get("description", "")


@pytest.mark.asyncio
async def test_after_tool_call_skips_audit_for_non_notify_tools():
    """_after_tool_call does NOT write audit records for non-NOTIFY_PM tools."""
    scope = _scope()
    factory = _fake_session_factory()

    registry = ToolRegistry(tool_names=[], scope=scope, session_factory=factory)

    call = _make_tool_call("query_data", {"query_type": "feedback_count"})
    result = {"role": "tool", "content": "Total: 0"}

    with patch("hive.agent.tools.registry.ScopedDB") as MockScopedDB:
        mock_db_instance = AsyncMock()
        MockScopedDB.return_value = mock_db_instance

        await registry._after_tool_call(call, result)

    mock_db_instance.insert.assert_not_awaited()


@pytest.mark.asyncio
async def test_after_tool_call_skips_audit_when_no_session_factory():
    """_after_tool_call gracefully skips audit write when session_factory is None."""
    scope = _scope()
    registry = ToolRegistry(tool_names=[], scope=scope)  # no session_factory

    call = _make_tool_call("create_scout")
    result = {"role": "tool", "content": "Scout created"}

    # Should not raise even without a session_factory
    with patch("hive.agent.tools.registry.ScopedDB") as MockScopedDB:
        mock_db_instance = AsyncMock()
        MockScopedDB.return_value = mock_db_instance

        await registry._after_tool_call(call, result)

    mock_db_instance.insert.assert_not_awaited()
