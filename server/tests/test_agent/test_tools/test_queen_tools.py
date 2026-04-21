"""Tests for Queen platform-monitoring tools."""

from __future__ import annotations

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock

import pytest

from hive.agent.scope import AgentScope
from hive.agent.tools.queen_tools import (
    AggregatePlatformMetricsTool,
    CheckPlatformHealthTool,
    RestartKeeperTool,
)


def _scope() -> AgentScope:
    return AgentScope(project_id="__platform__", agent_id="queen:__platform__")


def _fake_session_factory(metrics=None):
    """Return an async context-manager factory yielding a mock session."""
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = metrics or []
    mock_session.execute = AsyncMock(return_value=mock_result)

    @asynccontextmanager
    async def factory():
        yield mock_session

    return factory


def _session_factory_with_session(metrics=None):
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = metrics or []
    mock_session.execute = AsyncMock(return_value=mock_result)
    mock_session.add = MagicMock()

    @asynccontextmanager
    async def factory():
        yield mock_session

    return factory, mock_session


# ---------------------------------------------------------------------------
# CheckPlatformHealthTool
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_check_platform_health_no_pool():
    tool = CheckPlatformHealthTool(scope=_scope(), pool=None)
    result = await tool.execute()
    assert "not available" in result.lower()


@pytest.mark.asyncio
async def test_check_platform_health_no_agents():
    mock_pool = AsyncMock()
    mock_pool.list_agents = AsyncMock(return_value=[])
    tool = CheckPlatformHealthTool(scope=_scope(), pool=mock_pool)
    result = await tool.execute()
    assert "no agents" in result.lower()


@pytest.mark.asyncio
async def test_check_platform_health_healthy_agents():
    mock_pool = AsyncMock()
    mock_pool.list_agents = AsyncMock(return_value=[
        {"agent_id": "keeper:proj1", "role": "keeper", "idle_seconds": 120, "is_idle": False},
        {"agent_id": "scout:proj1:g1", "role": "scout", "idle_seconds": 60, "is_idle": False},
    ])
    tool = CheckPlatformHealthTool(scope=_scope(), pool=mock_pool)
    result = await tool.execute()
    assert "keeper:proj1" in result
    assert "All agents healthy" in result
    assert "SILENT" not in result


@pytest.mark.asyncio
async def test_check_platform_health_silent_agent():
    mock_pool = AsyncMock()
    mock_pool.list_agents = AsyncMock(return_value=[
        {
            "agent_id": "keeper:stuck_proj",
            "role": "keeper",
            "idle_seconds": 2000,  # >30 min
            "is_idle": True,
        },
    ])
    session_factory, session = _session_factory_with_session()
    tool = CheckPlatformHealthTool(scope=_scope(), pool=mock_pool, session_factory=session_factory)
    result = await tool.execute()
    assert "ALERT" in result
    assert "keeper:stuck_proj" in result
    assert "SILENT" in result
    session.add.assert_called_once()
    session.commit.assert_awaited_once()


# ---------------------------------------------------------------------------
# AggregatePlatformMetricsTool
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_aggregate_metrics_no_session_factory():
    tool = AggregatePlatformMetricsTool(scope=_scope(), session_factory=None)
    result = await tool.execute()
    assert "not available" in result.lower()


@pytest.mark.asyncio
async def test_aggregate_metrics_empty():
    tool = AggregatePlatformMetricsTool(scope=_scope(), session_factory=_fake_session_factory([]))
    result = await tool.execute(hours=24)
    assert "0" in result
    assert "Runs recorded: 0" in result


@pytest.mark.asyncio
async def test_aggregate_metrics_with_data():
    metric1 = MagicMock()
    metric1.value = {"input_tokens": 100, "output_tokens": 50}
    metric2 = MagicMock()
    metric2.value = {"input_tokens": 200, "output_tokens": 80}

    tool = AggregatePlatformMetricsTool(
        scope=_scope(),
        session_factory=_fake_session_factory([metric1, metric2]),
    )
    result = await tool.execute(hours=24)
    assert "Runs recorded: 2" in result
    assert "300" in result   # total input: 100+200
    assert "130" in result   # total output: 50+80
    assert "430" in result   # grand total


# ---------------------------------------------------------------------------
# RestartKeeperTool
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_restart_keeper_no_pool():
    tool = RestartKeeperTool(scope=_scope(), pool=None)
    result = await tool.execute(project_id="proj1")
    assert "not available" in result.lower()


@pytest.mark.asyncio
async def test_restart_keeper_calls_pool_release():
    mock_pool = AsyncMock()
    mock_pool.release = AsyncMock()
    session_factory, session = _session_factory_with_session()
    tool = RestartKeeperTool(scope=_scope(), pool=mock_pool, session_factory=session_factory)

    result = await tool.execute(project_id="project_alpha")

    mock_pool.release.assert_awaited_once_with("keeper:project_alpha")
    assert "project_alpha" in result
    assert "released" in result.lower() or "restart" in result.lower()
    assert session.add.call_count == 2
    platform_change = session.add.call_args_list[0].args[0]
    project_change = session.add.call_args_list[1].args[0]
    assert platform_change.project_id is None
    assert project_change.project_id == "project_alpha"
    assert project_change.agent_id == "queen:__platform__"
    assert "run_id=" in project_change.diff_content
    assert session.commit.await_count == 2


# ---------------------------------------------------------------------------
# Registry registration
# ---------------------------------------------------------------------------


def test_queen_tools_registered_in_tool_registry():
    from hive.agent.tools.base import TOOL_REGISTRY

    assert "check_platform_health" in TOOL_REGISTRY
    assert "aggregate_metrics" in TOOL_REGISTRY
    assert "restart_keeper" in TOOL_REGISTRY
