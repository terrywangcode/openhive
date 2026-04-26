"""Tests for deferred capability discovery in ToolRegistry."""

from __future__ import annotations

import json
import os
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
import yaml

from hive import runtime_workspace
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


def _write_skill(
    root: Path,
    *,
    skill_name: str,
    version: str,
    description: str,
    capabilities: list[str] | None = None,
) -> None:
    skill_dir = root / skill_name
    (skill_dir / "scripts").mkdir(parents=True, exist_ok=True)
    capabilities_block = ""
    if capabilities:
        capabilities_block = "capabilities:\n" + "".join(f"  - {capability}\n" for capability in capabilities)
    (skill_dir / "SKILL.md").write_text(
        (
            f"---\nname: {skill_name}\nversion: {version}\ndescription: {description}\n"
            f"skill_type: handler\n{capabilities_block}---\n"
        ),
        encoding="utf-8",
    )
    (skill_dir / "scripts" / "run.py").write_text("print('ok')\n", encoding="utf-8")


def _link_builtin_skills(tmp_path: Path) -> None:
    source = Path(__file__).resolve().parents[3] / "skills"
    target = tmp_path / "skills"
    if target.exists():
        return
    os.symlink(source, target, target_is_directory=True)


def _use_tmp_runtime_workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("HIVE_WORKSPACE", raising=False)
    monkeypatch.setattr(runtime_workspace, "_REPO_ROOT", tmp_path)


def _write_project_config(
    root: Path,
    *,
    project_id: str,
    enabled_extensions: list[str] | None = None,
) -> None:
    project_dir = root / "projects" / project_id
    project_dir.mkdir(parents=True, exist_ok=True)
    (project_dir / "config.yaml").write_text(
        yaml.safe_dump(
            {
                "project": {"id": project_id},
                "keeper": {
                    "installed_skills": [],
                    "enabled_extensions": enabled_extensions or [],
                },
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )


def _write_group_config(
    root: Path,
    *,
    project_id: str,
    group_id: str,
    enabled_extensions: list[str] | None = None,
) -> None:
    group_dir = root / "projects" / project_id / "groups" / group_id
    group_dir.mkdir(parents=True, exist_ok=True)
    (group_dir / "config.yaml").write_text(
        yaml.safe_dump(
            {
                "group": {"id": group_id},
                "installed_skills": [],
                "enabled_extensions": enabled_extensions or [],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )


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
    assert "run_project_command" in names
    assert "install_skill" not in names
    assert query_schema["capability_ids"] == ["core.data.query"]
    assert query_schema["capabilities"][0]["title"] == "Query scoped data"


def test_browser_tools_are_hidden_until_browser_extension_is_active(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    _use_tmp_runtime_workspace(tmp_path, monkeypatch)
    _write_project_config(tmp_path, project_id="proj_caps")

    registry = ToolRegistry(
        tool_names=[
            "browser_open_session",
            "browser_navigate",
            "browser_wait_for",
            "browser_snapshot",
            "browser_interact",
            "browser_close_session",
            "query_data",
        ],
        scope=_keeper_scope(),
    )

    names = [schema["name"] for schema in registry.schemas()]

    assert "query_data" in names
    assert "discover_capabilities" in names
    assert "browser_open_session" not in names
    assert "browser_snapshot" not in names


def test_browser_tools_are_exposed_after_browser_extension_activation_sync(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    _use_tmp_runtime_workspace(tmp_path, monkeypatch)
    _write_project_config(tmp_path, project_id="proj_caps", enabled_extensions=["plugin.governed.browser"])

    registry = ToolRegistry(
        tool_names=[
            "browser_open_session",
            "browser_navigate",
            "browser_wait_for",
            "browser_snapshot",
            "browser_interact",
            "browser_close_session",
            "query_data",
        ],
        scope=_keeper_scope(),
    )

    names = [schema["name"] for schema in registry.schemas()]

    assert "browser_open_session" in names
    assert "browser_snapshot" in names
    assert "browser_close_session" in names


def test_search_live_is_hidden_until_live_search_extension_is_active(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    _use_tmp_runtime_workspace(tmp_path, monkeypatch)
    _write_group_config(tmp_path, project_id="proj_caps", group_id="grp_caps")

    registry = ToolRegistry(
        tool_names=["search_live", "run_skill", "send_message", "record_signal", "recall_memory"],
        scope=_scout_scope(),
    )

    names = [schema["name"] for schema in registry.schemas()]

    assert "search_live" not in names
    assert "discover_capabilities" in names
    assert "run_skill" in names


def test_search_live_is_exposed_after_live_search_extension_activation_sync(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    _use_tmp_runtime_workspace(tmp_path, monkeypatch)
    _write_group_config(
        tmp_path,
        project_id="proj_caps",
        group_id="grp_caps",
        enabled_extensions=["plugin.live.search"],
    )

    registry = ToolRegistry(
        tool_names=["search_live", "run_skill", "send_message", "record_signal", "recall_memory"],
        scope=_scout_scope(),
    )

    names = [schema["name"] for schema in registry.schemas()]

    assert "search_live" in names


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
async def test_discover_capabilities_searches_installed_skills(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    _use_tmp_runtime_workspace(tmp_path, monkeypatch)
    _link_builtin_skills(tmp_path)

    registry = ToolRegistry(
        tool_names=["run_skill", "send_message"],
        scope=_scout_scope(),
        skills=["data-query-basic"],
    )
    registry._validator.validate = MagicMock(return_value=(True, ""))
    registry._before_tool_call = AsyncMock(return_value=None)
    registry._after_tool_call = AsyncMock(return_value=None)

    results = await registry.execute_envelopes(
        [_call("discover_capabilities", "disc_2", query="query", kind="skills")]
    )

    payload = json.loads(results[0].content)

    assert payload["matched_tools"] == []
    assert payload["matched_skills"][0]["name"] == "data-query-basic"
    assert "quer" in payload["matched_skills"][0]["description"].lower()


@pytest.mark.asyncio
async def test_discover_capabilities_recommends_document_starter_before_activation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    _use_tmp_runtime_workspace(tmp_path, monkeypatch)
    _link_builtin_skills(tmp_path)

    registry = ToolRegistry(
        tool_names=["query_data"],
        scope=_keeper_scope(),
        skills=[],
    )
    registry._validator.validate = MagicMock(return_value=(True, ""))
    registry._before_tool_call = AsyncMock(return_value=None)
    registry._after_tool_call = AsyncMock(return_value=None)

    results = await registry.execute_envelopes(
        [_call("discover_capabilities", "disc_doc_1", query="read a local pdf document", kind="skills")]
    )

    payload = json.loads(results[0].content)

    assert payload["matched_skills"] == []
    assert payload["recommended_assignment_type"] == "project"
    assert payload["activation_state"] == "not_installed"
    assert [item["extension_id"] for item in payload["matched_extensions"]] == [
        "bundle.document.assistant",
        "skill_pack.document.reader",
        "blueprint.document.assistant",
    ]


@pytest.mark.asyncio
async def test_discover_capabilities_recommends_presentation_starter_before_activation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    _use_tmp_runtime_workspace(tmp_path, monkeypatch)
    _link_builtin_skills(tmp_path)

    registry = ToolRegistry(
        tool_names=["start_dev_task", "get_dev_task_status"],
        scope=_keeper_scope(),
        skills=[],
    )
    registry._validator.validate = MagicMock(return_value=(True, ""))
    registry._before_tool_call = AsyncMock(return_value=None)
    registry._after_tool_call = AsyncMock(return_value=None)

    results = await registry.execute_envelopes(
        [
            _call(
                "discover_capabilities",
                "disc_pptx_1",
                query="Create a reviewable PowerPoint deck for the launch review.",
                kind="skills",
            )
        ]
    )

    payload = json.loads(results[0].content)

    assert payload["matched_skills"] == []
    assert payload["recommended_assignment_type"] == "project"
    assert payload["activation_state"] == "not_installed"
    assert [item["extension_id"] for item in payload["matched_extensions"]] == [
        "bundle.presentation.authoring",
        "plugin.presentation.authoring",
        "blueprint.presentation.authoring",
    ]


@pytest.mark.asyncio
async def test_discover_capabilities_recommends_browser_starter_before_activation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    _use_tmp_runtime_workspace(tmp_path, monkeypatch)
    _link_builtin_skills(tmp_path)

    registry = ToolRegistry(
        tool_names=["query_data"],
        scope=_keeper_scope(),
        skills=[],
    )
    registry._validator.validate = MagicMock(return_value=(True, ""))
    registry._before_tool_call = AsyncMock(return_value=None)
    registry._after_tool_call = AsyncMock(return_value=None)

    results = await registry.execute_envelopes(
        [
            _call(
                "discover_capabilities",
                "disc_browser_1",
                query="Use a governed browser session to navigate github.com and click a link on the website.",
                kind="skills",
            )
        ]
    )

    payload = json.loads(results[0].content)

    assert payload["matched_skills"] == []
    assert payload["recommended_assignment_type"] == "project"
    assert payload["activation_state"] == "not_installed"
    assert [item["extension_id"] for item in payload["matched_extensions"]] == [
        "plugin.governed.browser",
    ]


@pytest.mark.asyncio
async def test_discover_capabilities_does_not_expose_browser_tools_via_tool_search_when_inactive(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    _use_tmp_runtime_workspace(tmp_path, monkeypatch)
    _write_project_config(tmp_path, project_id="proj_caps")

    registry = ToolRegistry(
        tool_names=[
            "browser_open_session",
            "browser_navigate",
            "browser_wait_for",
            "browser_snapshot",
            "browser_interact",
            "browser_close_session",
            "query_data",
        ],
        scope=_keeper_scope(),
        skills=[],
    )
    registry._validator.validate = MagicMock(return_value=(True, ""))
    registry._before_tool_call = AsyncMock(return_value=None)
    registry._after_tool_call = AsyncMock(return_value=None)

    results = await registry.execute_envelopes(
        [
            _call(
                "discover_capabilities",
                "disc_browser_tools_1",
                query="Use a governed browser session to inspect the website.",
                kind="tools",
            )
        ]
    )

    payload = json.loads(results[0].content)

    assert payload["matched_tools"] == []
    assert [item["extension_id"] for item in payload["matched_extensions"]] == ["plugin.governed.browser"]


@pytest.mark.asyncio
async def test_discover_capabilities_recommends_live_search_before_activation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    _use_tmp_runtime_workspace(tmp_path, monkeypatch)
    _link_builtin_skills(tmp_path)
    _write_group_config(tmp_path, project_id="proj_caps", group_id="grp_caps")

    registry = ToolRegistry(
        tool_names=["search_live", "run_skill", "send_message", "record_signal", "recall_memory"],
        scope=_scout_scope(),
        skills=[],
    )
    registry._validator.validate = MagicMock(return_value=(True, ""))
    registry._before_tool_call = AsyncMock(return_value=None)
    registry._after_tool_call = AsyncMock(return_value=None)

    results = await registry.execute_envelopes(
        [
            _call(
                "discover_capabilities",
                "disc_search_1",
                query="Use fresh web search to find the latest information about OpenHive releases.",
                kind="skills",
            )
        ]
    )

    payload = json.loads(results[0].content)

    assert payload["matched_skills"] == []
    assert payload["recommended_assignment_type"] == "agent"
    assert payload["activation_state"] == "not_installed"
    assert [item["extension_id"] for item in payload["matched_extensions"]] == [
        "plugin.live.search",
    ]


@pytest.mark.asyncio
async def test_discover_capabilities_does_not_expose_live_search_via_tool_search_when_inactive(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    _use_tmp_runtime_workspace(tmp_path, monkeypatch)
    _write_group_config(tmp_path, project_id="proj_caps", group_id="grp_caps")

    registry = ToolRegistry(
        tool_names=["search_live", "run_skill", "send_message", "record_signal", "recall_memory"],
        scope=_scout_scope(),
        skills=[],
    )
    registry._validator.validate = MagicMock(return_value=(True, ""))
    registry._before_tool_call = AsyncMock(return_value=None)
    registry._after_tool_call = AsyncMock(return_value=None)

    results = await registry.execute_envelopes(
        [
            _call(
                "discover_capabilities",
                "disc_search_tools_1",
                query="Search the web for the latest OpenHive release notes.",
                kind="tools",
            )
        ]
    )

    payload = json.loads(results[0].content)

    assert payload["matched_tools"] == []
    assert [item["extension_id"] for item in payload["matched_extensions"]] == ["plugin.live.search"]


@pytest.mark.asyncio
async def test_discover_capabilities_marks_presentation_starter_active_after_enable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    _use_tmp_runtime_workspace(tmp_path, monkeypatch)
    _link_builtin_skills(tmp_path)
    (tmp_path / "projects" / "proj_caps").mkdir(parents=True, exist_ok=True)

    from hive.extensions.hub import build_local_extension_marketplace_service

    service = build_local_extension_marketplace_service(tmp_path / "projects")
    service.install_extension(
        source_id="builtin",
        extension_id="bundle.presentation.authoring",
        version="0.9.0",
        installed_by="ou_admin",
    )
    service.set_enabled(extension_id="bundle.presentation.authoring", enabled=True)

    registry = ToolRegistry(
        tool_names=["start_dev_task", "get_dev_task_status"],
        scope=_keeper_scope(),
        skills=[],
    )
    registry._validator.validate = MagicMock(return_value=(True, ""))
    registry._before_tool_call = AsyncMock(return_value=None)
    registry._after_tool_call = AsyncMock(return_value=None)

    results = await registry.execute_envelopes(
        [
            _call(
                "discover_capabilities",
                "disc_pptx_2",
                query="Create a slide deck in PPTX format for the PM review.",
                kind="skills",
            )
        ]
    )

    payload = json.loads(results[0].content)

    assert payload["activation_state"] == "active"
    assert payload["matched_extensions"] == []


@pytest.mark.asyncio
async def test_discover_capabilities_marks_live_search_active_after_enable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    _use_tmp_runtime_workspace(tmp_path, monkeypatch)
    _link_builtin_skills(tmp_path)
    _write_group_config(
        tmp_path,
        project_id="proj_caps",
        group_id="grp_caps",
        enabled_extensions=["plugin.live.search"],
    )

    registry = ToolRegistry(
        tool_names=["search_live", "run_skill", "send_message", "record_signal", "recall_memory"],
        scope=_scout_scope(),
        skills=[],
    )
    registry._validator.validate = MagicMock(return_value=(True, ""))
    registry._before_tool_call = AsyncMock(return_value=None)
    registry._after_tool_call = AsyncMock(return_value=None)

    results = await registry.execute_envelopes(
        [
            _call(
                "discover_capabilities",
                "disc_search_2",
                query="Search the web for the latest OpenHive capability-pack docs.",
                kind="skills",
            )
        ]
    )

    payload = json.loads(results[0].content)

    assert payload["activation_state"] == "active"
    assert payload["matched_extensions"] == []


@pytest.mark.asyncio
async def test_inactive_browser_tool_execution_is_blocked(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    _use_tmp_runtime_workspace(tmp_path, monkeypatch)
    _write_project_config(tmp_path, project_id="proj_caps")

    registry = ToolRegistry(
        tool_names=[
            "browser_open_session",
            "browser_navigate",
            "browser_wait_for",
            "browser_snapshot",
            "browser_interact",
            "browser_close_session",
        ],
        scope=_keeper_scope(),
    )

    results = await registry.execute_envelopes(
        [_call("browser_open_session", "browser_blocked_1", fixture_id="benchmark-browser-review")]
    )

    assert results[0].is_error is True
    assert "plugin.governed.browser" in results[0].content


@pytest.mark.asyncio
async def test_inactive_search_live_execution_is_blocked(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    _use_tmp_runtime_workspace(tmp_path, monkeypatch)
    _write_group_config(tmp_path, project_id="proj_caps", group_id="grp_caps")

    registry = ToolRegistry(
        tool_names=["search_live", "run_skill", "send_message", "record_signal", "recall_memory"],
        scope=_scout_scope(),
    )

    results = await registry.execute_envelopes(
        [_call("search_live", "search_blocked_1", query="latest OpenHive release notes")]
    )

    assert results[0].is_error is True
    assert "plugin.live.search" in results[0].content


@pytest.mark.asyncio
async def test_discover_capabilities_marks_browser_starter_active_after_enable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    _use_tmp_runtime_workspace(tmp_path, monkeypatch)
    _link_builtin_skills(tmp_path)
    _write_project_config(tmp_path, project_id="proj_caps", enabled_extensions=["plugin.governed.browser"])

    registry = ToolRegistry(
        tool_names=["query_data"],
        scope=_keeper_scope(),
        skills=[],
    )
    registry._validator.validate = MagicMock(return_value=(True, ""))
    registry._before_tool_call = AsyncMock(return_value=None)
    registry._after_tool_call = AsyncMock(return_value=None)

    results = await registry.execute_envelopes(
        [
            _call(
                "discover_capabilities",
                "disc_browser_2",
                query="Use a governed browser session for website automation and inspect github.com.",
                kind="skills",
            )
        ]
    )

    payload = json.loads(results[0].content)

    assert payload["activation_state"] == "active"
    assert payload["matched_extensions"] == []


@pytest.mark.asyncio
async def test_discover_capabilities_prefers_installed_document_skills_after_activation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    _use_tmp_runtime_workspace(tmp_path, monkeypatch)
    _link_builtin_skills(tmp_path)
    (tmp_path / "projects" / "proj_caps").mkdir(parents=True, exist_ok=True)

    registry = ToolRegistry(
        tool_names=["run_skill", "send_message"],
        scope=_scout_scope(),
        skills=[{"name": "document-reader-pdf", "version": "1.0.0", "source": "builtin"}],
    )
    registry._validator.validate = MagicMock(return_value=(True, ""))
    registry._before_tool_call = AsyncMock(return_value=None)
    registry._after_tool_call = AsyncMock(return_value=None)

    results = await registry.execute_envelopes(
        [_call("discover_capabilities", "disc_doc_2", query="summarize this pdf file", kind="skills")]
    )

    payload = json.loads(results[0].content)

    assert payload["activation_state"] == "active"
    assert payload["matched_extensions"] == []
    assert payload["matched_skills"][0]["name"] == "document-reader-pdf"


@pytest.mark.asyncio
async def test_discover_capabilities_uses_exact_installed_skill_assignment(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    _use_tmp_runtime_workspace(tmp_path, monkeypatch)
    builtin_root = tmp_path / "skills"
    project_root = tmp_path / "projects" / "proj_caps" / "skills" / "promoted"
    _write_skill(
        builtin_root,
        skill_name="shared-skill",
        version="2.0.0",
        description="builtin analytics summary",
        capabilities=["analytics"],
    )
    _write_skill(
        project_root,
        skill_name="shared-skill",
        version="1.0.0",
        description="legacy workflow recovery",
        capabilities=["workflow-recovery"],
    )
    (project_root / "shared-skill" / "SKILL.md").write_text(
        (
            "---\nname: shared-skill\nversion: 1.0.0\ndescription: legacy workflow recovery\n"
            "skill_type: handler\ncapabilities:\n  - workflow-recovery\n---\n"
            "# shared-skill\n\n"
            "Ask for the failed workflow ID before taking recovery steps.\n"
            "- Confirm whether the incident is still active.\n"
        ),
        encoding="utf-8",
    )

    registry = ToolRegistry(
        tool_names=["run_skill", "send_message"],
        scope=_scout_scope(),
        skills=[{"name": "shared-skill", "version": "1.0.0", "source": "project-local"}],
    )
    registry._validator.validate = MagicMock(return_value=(True, ""))
    registry._before_tool_call = AsyncMock(return_value=None)
    registry._after_tool_call = AsyncMock(return_value=None)

    results = await registry.execute_envelopes(
        [_call("discover_capabilities", "disc_3", query="workflow recovery", kind="skills")]
    )

    payload = json.loads(results[0].content)
    schema_dump = json.dumps(registry.schemas(), ensure_ascii=False)

    assert payload["matched_tools"] == []
    assert "Ask for the failed workflow ID" not in schema_dump
    assert payload["matched_skills"] == [
        {
            "name": "shared-skill",
            "version": "1.0.0",
            "source": "project-local",
            "description": "legacy workflow recovery",
            "capabilities": ["workflow-recovery"],
            "usage_hint": (
                "# shared-skill\n\n"
                "Ask for the failed workflow ID before taking recovery steps.\n"
                "- Confirm whether the incident is still active."
            ),
            "usage_hint_truncated": False,
        }
    ]
