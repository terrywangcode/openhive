"""Tests for built-in capability bindings on tools and workspace actions."""

from __future__ import annotations

from hive.capabilities import (
    resolve_tool_capability_specs,
    resolve_workspace_action_capability_specs,
    serialize_capability_specs,
)


def test_builtin_tool_capability_bindings_resolve_known_specs() -> None:
    assert [spec.id for spec in resolve_tool_capability_specs("browser_open_session")] == [
        "web.browser.session.manage",
    ]
    assert [spec.id for spec in resolve_tool_capability_specs("browser_snapshot")] == [
        "web.browser.page.read",
    ]
    assert [spec.id for spec in resolve_tool_capability_specs("browser_interact")] == [
        "web.browser.page.interact",
    ]
    assert [spec.id for spec in resolve_tool_capability_specs("search_live")] == [
        "web.search.live",
    ]
    assert [spec.id for spec in resolve_tool_capability_specs("query_data")] == [
        "core.data.query",
    ]
    assert [spec.id for spec in resolve_tool_capability_specs("notify_pm")] == [
        "communication.pm.notify",
    ]
    assert [spec.id for spec in resolve_tool_capability_specs("install_keeper_skill")] == [
        "project.skill.manage",
    ]
    assert [spec.id for spec in resolve_tool_capability_specs("run_project_command")] == [
        "workspace.command.exec",
    ]


def test_builtin_workspace_action_bindings_group_related_primitives() -> None:
    assert [
        spec.id for spec in resolve_workspace_action_capability_specs("workspace.file.read")
    ] == ["workspace.file.read"]
    assert [
        spec.id for spec in resolve_workspace_action_capability_specs("workspace.file.search")
    ] == ["workspace.file.read"]
    assert [
        spec.id for spec in resolve_workspace_action_capability_specs("dev_task.patch.apply")
    ] == [
        "workspace.task.manage",
        "governance.change.review",
    ]


def test_capability_serialization_exposes_stable_metadata_fields() -> None:
    payload = serialize_capability_specs(resolve_tool_capability_specs("create_scout"))

    assert payload == (
        {
            "id": "project.scout.manage",
            "title": "Manage scouts",
            "description": "Create and configure scout agents for project group monitoring.",
            "kind": "project_management",
            "scope": "project",
            "stable": True,
            "tags": ["agents", "scout"],
        },
    )
