"""Tests for governed browser tool registration, routing, and error mapping."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
import yaml

from hive import runtime_workspace
from hive.agent.scope import AgentScope
from hive.agent.tools.base import TOOL_REGISTRY
from hive.agent.tools.browser_tools import BrowserInteractTool, BrowserOpenSessionTool, BrowserSnapshotTool
from hive.agent.tools.registry import ToolRegistry
from hive.browser.errors import BrowserSessionNotFoundError
from hive.browser.types import (
    BrowserOpenSessionResult,
    BrowserSnapshotPayload,
    BrowserSnapshotResult,
)


def _scope() -> AgentScope:
    return AgentScope(project_id="proj_browser", agent_id="keeper:proj_browser")


def _activate_browser_extension(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project_dir = tmp_path / "projects" / "proj_browser"
    project_dir.mkdir(parents=True, exist_ok=True)
    (project_dir / "config.yaml").write_text(
        yaml.safe_dump(
            {
                "project": {"id": "proj_browser"},
                "keeper": {"installed_skills": [], "enabled_extensions": ["plugin.governed.browser"]},
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("HIVE_WORKSPACE", raising=False)
    monkeypatch.setattr(runtime_workspace, "_REPO_ROOT", tmp_path)


def test_browser_tools_are_registered() -> None:
    assert "browser_open_session" in TOOL_REGISTRY
    assert "browser_snapshot" in TOOL_REGISTRY
    assert "browser_interact" in TOOL_REGISTRY
    assert "browser_close_session" in TOOL_REGISTRY


def test_browser_tools_exposed_in_keeper_registry_schema(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _activate_browser_extension(tmp_path, monkeypatch)
    registry = ToolRegistry(
        tool_names=[
            "browser_open_session",
            "browser_navigate",
            "browser_wait_for",
            "browser_snapshot",
            "browser_interact",
            "browser_close_session",
        ],
        scope=_scope(),
    )

    schemas = {schema["name"]: schema for schema in registry.schemas()}

    assert schemas["browser_open_session"]["capability_ids"] == ["web.browser.session.manage"]
    assert schemas["browser_snapshot"]["capability_ids"] == ["web.browser.page.read"]
    assert schemas["browser_interact"]["capability_ids"] == ["web.browser.page.interact"]


@pytest.mark.asyncio
async def test_browser_open_session_tool_routes_to_service() -> None:
    service = MagicMock()
    service.open_session = AsyncMock(
        return_value=BrowserOpenSessionResult(
            session_id="sess-1",
            current_url="http://127.0.0.1:8765/index.html",
            page_title="Fixture start",
            origin="http://127.0.0.1:8765",
        )
    )
    tool = BrowserOpenSessionTool(scope=_scope(), browser_service=service)

    result = await tool.execute(start_url="http://127.0.0.1:8765/index.html")

    payload = json.loads(result)
    assert payload["session_id"] == "sess-1"
    service.open_session.assert_awaited_once()


@pytest.mark.asyncio
async def test_browser_snapshot_tool_serializes_structured_snapshot() -> None:
    service = MagicMock()
    service.snapshot = AsyncMock(
        return_value=BrowserSnapshotResult(
            session_id="sess-1",
            current_url="http://127.0.0.1:8765/index.html",
            page_title="Fixture start",
            snapshot=BrowserSnapshotPayload(snapshot_id="snap-1", visible_text="Proof token", elements=()),
        )
    )
    tool = BrowserSnapshotTool(scope=_scope(), browser_service=service)

    result = await tool.execute(session_id="sess-1")

    payload = json.loads(result)
    assert payload["snapshot"]["snapshot_id"] == "snap-1"
    assert payload["snapshot"]["visible_text"] == "Proof token"


@pytest.mark.asyncio
async def test_browser_interact_tool_returns_typed_browser_errors() -> None:
    service = MagicMock()
    service.interact = AsyncMock(side_effect=BrowserSessionNotFoundError("missing-session"))
    tool = BrowserInteractTool(scope=_scope(), browser_service=service)

    result = await tool.execute(session_id="missing-session", action="click", element_ref="snap-1:button-1")

    payload = json.loads(result)
    assert payload["error_code"] == "browser_session_not_found"
