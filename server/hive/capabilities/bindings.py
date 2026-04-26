"""Capability bindings for built-in tools and governed workspace actions."""

from __future__ import annotations

from collections.abc import Iterable

from hive.capabilities.registry import BUILTIN_CAPABILITY_REGISTRY, CapabilitySpec

BUILTIN_TOOL_CAPABILITY_IDS: dict[str, tuple[str, ...]] = {
    "aggregate_metrics": ("platform.metrics.read",),
    "apply_dev_task_patch": (
        "workspace.task.manage",
        "governance.change.review",
    ),
    "approve_change": ("governance.change.review",),
    "browser_close_session": ("web.browser.session.manage",),
    "browser_interact": ("web.browser.page.interact",),
    "browser_navigate": ("web.browser.page.read",),
    "browser_open_session": ("web.browser.session.manage",),
    "browser_snapshot": ("web.browser.page.read",),
    "browser_wait_for": ("web.browser.page.read",),
    "check_platform_health": ("platform.health.read",),
    "create_scout": ("project.scout.manage",),
    "deploy_pipeline": ("project.pipeline.deploy",),
    "evaluate_draft": ("project.skill.manage",),
    "get_dev_task_status": ("workspace.task.manage",),
    "get_pipeline_status": ("project.pipeline.deploy",),
    "install_keeper_skill": ("project.skill.manage",),
    "install_skill": ("project.skill.manage",),
    "notify_pm": ("communication.pm.notify",),
    "propose_installed_skill_edit": (
        "governance.change.propose",
        "project.skill.manage",
    ),
    "propose_signal_changes": ("governance.change.propose",),
    "promote_draft": ("project.skill.manage",),
    "query_data": ("core.data.query",),
    "recall_memory": ("core.memory.recall",),
    "restart_keeper": ("platform.agent.restart",),
    "search_live": ("web.search.live",),
    "run_project_command": ("workspace.command.exec",),
    "send_message": ("communication.message.send",),
    "start_dev_task": ("workspace.task.manage",),
    "update_config": ("project.config.manage",),
    "upgrade_keeper_skill": ("project.skill.manage",),
    "upgrade_skill": ("project.skill.manage",),
    "upsert_draft": ("project.skill.manage",),
    "record_signal": ("signal.queue.write",),
}

BUILTIN_WORKSPACE_ACTION_CAPABILITY_IDS: dict[str, tuple[str, ...]] = {
    "dev_task.artifact.read": ("workspace.task.manage",),
    "dev_task.create": ("workspace.task.manage",),
    "dev_task.patch.apply": (
        "workspace.task.manage",
        "governance.change.review",
    ),
    "dev_task.status.read": ("workspace.task.manage",),
    "workspace.command.exec": ("workspace.command.exec",),
    "workspace.file.list": ("workspace.file.read",),
    "workspace.file.patch": ("workspace.file.write",),
    "workspace.file.read": ("workspace.file.read",),
    "workspace.file.search": ("workspace.file.read",),
    "workspace.file.write": ("workspace.file.write",),
}


def resolve_tool_capability_ids(tool_name: str) -> tuple[str, ...]:
    """Return stable capability IDs for one built-in tool."""
    return BUILTIN_TOOL_CAPABILITY_IDS.get(tool_name, ())


def resolve_tool_capability_specs(tool_name: str) -> tuple[CapabilitySpec, ...]:
    """Resolve stable capability specs for one built-in tool."""
    return BUILTIN_CAPABILITY_REGISTRY.resolve_many(resolve_tool_capability_ids(tool_name))


def resolve_workspace_action_capability_ids(action_name: str) -> tuple[str, ...]:
    """Return stable capability IDs for one governed workspace action."""
    return BUILTIN_WORKSPACE_ACTION_CAPABILITY_IDS.get(action_name, ())


def resolve_workspace_action_capability_specs(action_name: str) -> tuple[CapabilitySpec, ...]:
    """Resolve stable capability specs for one governed workspace action."""
    return BUILTIN_CAPABILITY_REGISTRY.resolve_many(resolve_workspace_action_capability_ids(action_name))


def serialize_capability_specs(specs: Iterable[CapabilitySpec]) -> tuple[dict[str, object], ...]:
    """Convert capability specs into JSON-safe metadata payloads."""
    return tuple(
        {
            "id": spec.id,
            "title": spec.title,
            "description": spec.description,
            "kind": spec.kind.value,
            "scope": spec.scope.value,
            "stable": spec.stable,
            "tags": list(spec.tags),
        }
        for spec in specs
    )


for _capability_ids in (
    *BUILTIN_TOOL_CAPABILITY_IDS.values(),
    *BUILTIN_WORKSPACE_ACTION_CAPABILITY_IDS.values(),
):
    BUILTIN_CAPABILITY_REGISTRY.resolve_many(_capability_ids)
