"""Tests for Keeper child-agent delegation tools."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
import yaml

from hive.agent.scope import AgentScope
from hive.agent.tools.keeper_tools import (
    CloseDelegationTool,
    DelegateTaskTool,
    ListDelegationsTool,
    WaitForDelegationTool,
)
from hive.pool.base import ChildAgentTaskStatus
from hive.tracing import clear_run_id, set_run_id


def _scope(project_id: str = "test_proj") -> AgentScope:
    return AgentScope(project_id=project_id, agent_id=f"keeper:{project_id}")


def _status(
    *,
    task_id: str = "task_1",
    child_agent_id: str = "worker:test_proj:explorer:1234",
    profile_name: str | None = "explorer",
    status: str = "completed",
    last_output: str | None = "Drafted changelog.",
) -> ChildAgentTaskStatus:
    return ChildAgentTaskStatus(
        task_id=task_id,
        parent_agent_id="keeper:test_proj",
        child_agent_id=child_agent_id,
        profile_name=profile_name,
        status=status,
        created_at=1.0,
        updated_at=2.0,
        pending_messages=0,
        last_input="Generate the weekly changelog.",
        last_output=last_output,
        last_error=None,
    )


@pytest.mark.asyncio
async def test_delegate_task_spawns_worker_profile_and_waits_for_completion() -> None:
    pool = MagicMock()
    pool.spawn_child = AsyncMock(return_value=_status(status="queued", last_output=None))
    pool.wait_for_result = AsyncMock(return_value=_status())

    tool = DelegateTaskTool(scope=_scope(), pool=pool)

    set_run_id("run_parent")
    try:
        result = await tool.execute(
            task="Generate the weekly changelog from merged PRs.",
            worker_profile="explorer",
            wait_for_completion=True,
            timeout_seconds=30,
            tool_use_id="tool_123",
        )
    finally:
        clear_run_id()

    spawn_kwargs = pool.spawn_child.await_args.kwargs
    delegated_config = spawn_kwargs["config"]
    delegated_context = spawn_kwargs["delegation"]

    assert delegated_config.role == "worker"
    assert delegated_config.profile_name == "explorer"
    assert delegated_config.scope.project_id == "test_proj"
    assert delegated_context.parent_run_id == "run_parent"
    assert delegated_context.parent_tool_use_id == "tool_123"
    assert delegated_context.target_kind == "worker_profile"
    assert delegated_context.target_ref == "explorer"
    pool.wait_for_result.assert_awaited_once_with("task_1", timeout_seconds=30)
    assert "Delegation completed" in result
    assert "Drafted changelog." in result


@pytest.mark.asyncio
async def test_delegate_task_can_target_existing_scout(tmp_path) -> None:
    project_dir = tmp_path / "test_proj"
    group_dir = project_dir / "groups" / "oc_marketing_001"
    group_dir.mkdir(parents=True)
    (project_dir / "config.yaml").write_text(
        yaml.dump({"project": {"id": "test_proj"}}, sort_keys=False),
        encoding="utf-8",
    )
    (group_dir / "config.yaml").write_text(
        yaml.dump(
            {
                "group": {"id": "oc_marketing_001", "name": "Marketing Drafts", "type": "internal"},
                "scout": {"role": "You write changelogs."},
                "installed_skills": ["changelog-writer"],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    pool = MagicMock()
    pool.spawn_child = AsyncMock(
        return_value=_status(
            task_id="task_scout",
            child_agent_id="scout:test_proj:grp_uuid",
            profile_name="scout_default",
            status="queued",
            last_output=None,
        )
    )
    tool = DelegateTaskTool(scope=_scope(), pool=pool, workspace=tmp_path)
    tool.db.query = AsyncMock(
        return_value=[
            SimpleNamespace(
                id="grp_uuid",
                chat_id="oc_marketing_001",
                config_path="projects/test_proj/groups/oc_marketing_001/config.yaml",
            )
        ]
    )

    result = await tool.execute(
        task="Write this week's changelog.",
        group_id="oc_marketing_001",
        wait_for_completion=False,
    )

    spawn_kwargs = pool.spawn_child.await_args.kwargs
    delegated_config = spawn_kwargs["config"]

    assert delegated_config.role == "scout"
    assert delegated_config.agent_id == "scout:test_proj:grp_uuid"
    assert delegated_config.scope.group_id == "oc_marketing_001"
    assert delegated_config.skills[0].name == "changelog-writer"
    assert "Delegation queued" in result
    assert "task_scout" in result


@pytest.mark.asyncio
async def test_wait_list_and_close_delegation_tools_use_pool_status() -> None:
    rows = [
        _status(task_id="task_1"),
        _status(
            task_id="task_2",
            child_agent_id="scout:test_proj:grp_uuid",
            profile_name="scout_default",
            status="queued",
            last_output=None,
        ),
    ]
    pool = MagicMock()
    pool.wait_for_result = AsyncMock(return_value=rows[0])
    pool.list_child_tasks = AsyncMock(return_value=rows)
    pool.close_child = AsyncMock(return_value=None)

    wait_tool = WaitForDelegationTool(scope=_scope(), pool=pool)
    list_tool = ListDelegationsTool(scope=_scope(), pool=pool)
    close_tool = CloseDelegationTool(scope=_scope(), pool=pool)

    wait_result = await wait_tool.execute("task_1", timeout_seconds=10)
    list_result = await list_tool.execute()
    close_result = await close_tool.execute("task_2")

    assert "Delegation completed" in wait_result
    assert "task_id=task_1" in list_result
    assert "task_id=task_2" in list_result
    pool.close_child.assert_awaited_once_with("task_2")
    assert close_result == "Delegated child task task_2 closed."
