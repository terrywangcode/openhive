"""Tests for governed live-search tool registration, routing, and error mapping."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
import yaml

from hive import runtime_workspace
from hive.agent.scope import AgentScope
from hive.agent.tools.base import TOOL_REGISTRY
from hive.agent.tools.registry import ToolRegistry
from hive.agent.tools.search_tools import SearchLiveTool
from hive.search.errors import LiveSearchNoResultsError
from hive.search.types import LiveSearchResponse, LiveSearchResult


def _scope() -> AgentScope:
    return AgentScope(project_id="proj_search", group_id="grp_search", agent_id="scout:proj_search:grp_search")


def _activate_live_search_extension(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    group_dir = tmp_path / "projects" / "proj_search" / "groups" / "grp_search"
    group_dir.mkdir(parents=True, exist_ok=True)
    (group_dir / "config.yaml").write_text(
        yaml.safe_dump(
            {
                "group": {"id": "grp_search"},
                "installed_skills": [],
                "enabled_extensions": ["plugin.live.search"],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("HIVE_WORKSPACE", raising=False)
    monkeypatch.setattr(runtime_workspace, "_REPO_ROOT", tmp_path)


def test_search_live_tool_is_registered() -> None:
    assert "search_live" in TOOL_REGISTRY


def test_search_live_tool_exposed_in_scout_registry_schema(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _activate_live_search_extension(tmp_path, monkeypatch)
    registry = ToolRegistry(tool_names=["search_live"], scope=_scope())

    schemas = {schema["name"]: schema for schema in registry.schemas()}

    assert schemas["search_live"]["capability_ids"] == ["web.search.live"]


@pytest.mark.asyncio
async def test_search_live_tool_routes_to_service() -> None:
    service = MagicMock()
    service.search = AsyncMock(
        return_value=LiveSearchResponse(
            provider="fixture",
            query="openhive latest",
            retrieved_at=datetime(2024, 1, 1, tzinfo=UTC),
            request_id="fixture-1",
            results=(
                LiveSearchResult(
                    rank=1,
                    title="OpenHive Search",
                    url="https://example.com/search",
                    canonical_id="https://example.com/search",
                    snippet="Fresh result",
                    domain="example.com",
                ),
            ),
        )
    )
    tool = SearchLiveTool(scope=_scope(), search_service=service)

    result = await tool.execute(query="openhive latest")

    payload = json.loads(result)
    assert payload["provider"] == "fixture"
    assert payload["results"][0]["title"] == "OpenHive Search"
    service.search.assert_awaited_once()


@pytest.mark.asyncio
async def test_search_live_tool_returns_typed_search_errors() -> None:
    service = MagicMock()
    service.search = AsyncMock(side_effect=LiveSearchNoResultsError("missing"))
    tool = SearchLiveTool(scope=_scope(), search_service=service)

    result = await tool.execute(query="missing")

    payload = json.loads(result)
    assert payload["error_code"] == "search_no_results"
