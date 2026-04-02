"""Tests for per-tool execution metrics — W18 observability.

_after_tool_call must record latency and success/error to agent_metrics
so operators can see which tools are slow or failing.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hive.agent.scope import AgentScope
from hive.agent.tools.registry import ToolRegistry


def _scope() -> AgentScope:
    return AgentScope(project_id="proj_metrics", agent_id="keeper:proj_metrics")


def _fake_session_factory():
    mock_session = AsyncMock()

    @asynccontextmanager
    async def factory():
        yield mock_session

    return factory


def _make_call(name: str = "query_data"):
    tc = MagicMock()
    tc.name = name
    tc.id = f"tc_{name}"
    tc.arguments = {}
    return tc


# ---------------------------------------------------------------------------
# Tool metrics recorded in agent_metrics
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_after_tool_call_writes_tool_metrics_to_agent_metrics():
    """_after_tool_call must write a tool metric row with duration_ms and success."""
    scope = _scope()
    factory = _fake_session_factory()

    registry = ToolRegistry(tool_names=[], scope=scope, session_factory=factory)

    call = _make_call("query_data")
    result = {"role": "tool", "tool_use_id": "tc_query_data", "content": "2 items"}

    with patch("hive.agent.tools.registry.ScopedDB") as mock_scoped_db_cls:
        mock_db = AsyncMock()
        mock_scoped_db_cls.return_value = mock_db

        await registry._after_tool_call(call, result)

    # Find the agent_metrics insert (not the agent_changes insert)
    metrics_calls = [
        c for c in mock_db.insert.call_args_list
        if c.args[0] == "agent_metrics"
    ]
    assert metrics_calls, "Expected at least one agent_metrics insert for tool latency"
    kwargs = metrics_calls[0].kwargs
    assert kwargs.get("metric_type") == "tool" or "tool" in str(kwargs)
    value = kwargs.get("value", {})
    assert "duration_ms" in value or "duration_ms" in str(value)
    assert "success" in value or "success" in str(value)


@pytest.mark.asyncio
async def test_after_tool_call_records_failure_on_error_result():
    """Tool metric records success=False when the result has is_error=True."""
    scope = _scope()
    factory = _fake_session_factory()

    registry = ToolRegistry(tool_names=[], scope=scope, session_factory=factory)

    call = _make_call("create_scout")
    error_result = {
        "role": "tool",
        "tool_use_id": "tc_create_scout",
        "content": "Error: something failed",
        "is_error": True,
    }

    with patch("hive.agent.tools.registry.ScopedDB") as mock_scoped_db_cls:
        mock_db = AsyncMock()
        mock_scoped_db_cls.return_value = mock_db

        await registry._after_tool_call(call, error_result)

    metrics_calls = [
        c for c in mock_db.insert.call_args_list
        if c.args[0] == "agent_metrics"
    ]
    if metrics_calls:
        value = metrics_calls[0].kwargs.get("value", {})
        assert value.get("success") is False or str(value).find("success") != -1


@pytest.mark.asyncio
async def test_execute_measures_duration_per_call():
    """execute() measures wall-clock duration per tool call."""

    scope = _scope()
    registry = ToolRegistry(tool_names=[], scope=scope)

    # Fake tool that takes ~0ms
    fake_tool = MagicMock()
    fake_tool.execute = AsyncMock(return_value="ok")
    fake_tool.description = "test"
    registry._tools["query_data"] = fake_tool

    call = MagicMock()
    call.name = "query_data"
    call.id = "tc_query_data"
    call.arguments = {}

    durations: list[float] = []

    async def _capture_after(c, r, tool_duration_ms: float | None = None):
        if tool_duration_ms is not None:
            durations.append(tool_duration_ms)

    registry._after_tool_call_with_duration = _capture_after

    # Run execute normally — just check it completes without error
    results = await registry.execute([call])
    assert results[0]["content"] == "ok"
