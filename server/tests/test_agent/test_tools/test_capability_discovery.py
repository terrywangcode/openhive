"""Tests for deferred capability discovery in ToolRegistry."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from hive.agent.scope import AgentScope
from hive.agent.tools.registry import ToolRegistry


def _keeper_scope() -> AgentScope:
    return AgentScope(project_id="proj_caps", agent_id="keeper:proj_caps")


def _scout_scope() -> AgentScope:
    return AgentScope(
        project_id="proj_caps",
        group_id="grp_caps",
        agent_id="scout:proj_caps:grp_caps",
    )


def _call(name: str, call_id: str, **arguments):
    call = MagicMock()
    call.name = name
    call.id = call_id
    call.arguments = arguments
    return call


def test_schemas_hide_discoverable_keeper_tools_until_discovered():
    registry = ToolRegistry(
        tool_names=["query_data", "install_skill", "run_project_command"],
        scope=_keeper_scope(),
    )

    schemas = registry.schemas()
    names = [schema["name"] for schema in schemas]
    query_schema = next(schema for schema in schemas if schema["name"] == "query_data")

    assert "query_data" in names
    assert "discover_capabilities" in names
    assert "install_skill" not in names
    assert "run_project_command" not in names
    assert query_schema["capability_ids"] == ["core.data.query"]
    assert query_schema["capabilities"][0]["title"] == "Query scoped data"


@pytest.mark.asyncio
async def test_discover_capabilities_exposes_matching_optional_tools():
    registry = ToolRegistry(
        tool_names=["query_data", "install_skill", "run_project_command"],
        scope=_keeper_scope(),
    )
    registry._validator.validate = MagicMock(return_value=(True, ""))
    registry._before_tool_call = AsyncMock(return_value=None)
    registry._after_tool_call = AsyncMock(return_value=None)

    results = await registry.execute_envelopes(
        [_call("discover_capabilities", "disc_1", query="install skill", kind="tools")]
    )

    payload = json.loads(results[0].content)
    names = [schema["name"] for schema in registry.schemas()]

    assert payload["matched_tools"][0]["name"] == "install_skill"
    assert payload["matched_tools"][0]["capability_ids"] == ["project.skill.manage"]
    assert payload["matched_tools"][0]["capabilities"][0]["scope"] == "project"
    assert "install_skill" in names
    assert "query_data" in names


@pytest.mark.asyncio
async def test_discover_capabilities_searches_installed_skills():
    registry = ToolRegistry(
        tool_names=["run_skill", "send_message"],
        scope=_scout_scope(),
        skills=["data-query-basic", "feedback-detector-sentiment"],
    )
    registry._validator.validate = MagicMock(return_value=(True, ""))
    registry._before_tool_call = AsyncMock(return_value=None)
    registry._after_tool_call = AsyncMock(return_value=None)

    results = await registry.execute_envelopes(
        [_call("discover_capabilities", "disc_2", query="feedback", kind="skills")]
    )

    payload = json.loads(results[0].content)

    assert payload["matched_tools"] == []
    assert payload["matched_skills"][0]["name"] == "feedback-detector-sentiment"
    assert "feedback" in payload["matched_skills"][0]["description"].lower()
