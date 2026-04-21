"""Tests for untested Keeper tools and TOOL_REGISTRY registration."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import yaml

from hive.agent.scope import AgentScope
from hive.agent.tools.base import TOOL_REGISTRY
from hive.agent.tools.keeper_tools import (
    ApproveChangeTool,
    DeployPipelineTool,
    GetPipelineStatusTool,
)
from hive.agent.tools.registry import ToolRegistry
from hive.governance.change_control import ChangeReviewResult


def _scope(project_id: str = "test_proj") -> AgentScope:
    return AgentScope(project_id=project_id, agent_id=f"keeper:{project_id}")


# ---------------------------------------------------------------------------
# TOOL_REGISTRY — keeper tools must be registered
# ---------------------------------------------------------------------------


def test_all_keeper_tools_registered():
    # Import triggers registration via @register_tool
    import hive.agent.tools.keeper_tools  # noqa: F401

    expected = {
        "create_scout",
        "delegate_task",
        "wait_for_delegation",
        "list_delegations",
        "close_delegation",
        "upsert_draft",
        "evaluate_draft",
        "promote_draft",
        "propose_installed_skill_edit",
        "install_keeper_skill",
        "install_skill",
        "remove_keeper_skill",
        "remove_skill",
        "upgrade_keeper_skill",
        "upgrade_skill",
        "run_keeper_skill",
        "deploy_pipeline",
        "update_config",
        "approve_change",
        "propose_signal_changes",
        "query_data",
        "get_pipeline_status",
        "notify_pm",
        "run_project_command",
    }
    assert expected.issubset(set(TOOL_REGISTRY.keys()))


def test_each_tool_has_valid_schema():
    import hive.agent.tools.keeper_tools  # noqa: F401

    tool_names = [
        "create_scout",
        "delegate_task",
        "wait_for_delegation",
        "list_delegations",
        "close_delegation",
        "upsert_draft",
        "evaluate_draft",
        "promote_draft",
        "propose_installed_skill_edit",
        "install_keeper_skill",
        "install_skill",
        "remove_keeper_skill",
        "remove_skill",
        "upgrade_keeper_skill",
        "upgrade_skill",
        "run_keeper_skill",
        "deploy_pipeline",
        "update_config",
        "approve_change",
        "propose_signal_changes",
        "query_data",
        "get_pipeline_status",
        "notify_pm",
        "run_project_command",
    ]
    scope = _scope()
    for name in tool_names:
        cls = TOOL_REGISTRY[name]
        instance = cls(scope=scope)
        schema = instance.parameters_schema()
        assert "type" in schema, f"{name}.parameters_schema() missing 'type'"
        assert schema["type"] == "object", f"{name} schema type must be 'object'"


def test_tool_registry_injects_deployment_plugin_into_keeper_tools():
    scope = _scope()
    plugin = MagicMock()

    registry = ToolRegistry(
        tool_names=["deploy_pipeline", "get_pipeline_status"],
        scope=scope,
        deployment_plugin=plugin,
    )

    assert registry._tools["deploy_pipeline"]._deployment is plugin
    assert registry._tools["get_pipeline_status"]._deployment is plugin


def test_tool_registry_injects_evolution_plugin_into_keeper_tools():
    scope = _scope()
    plugin = MagicMock()

    registry = ToolRegistry(
        tool_names=["propose_signal_changes"],
        scope=scope,
        evolution_plugin=plugin,
    )

    assert registry._tools["propose_signal_changes"]._evolution is plugin


# ---------------------------------------------------------------------------
# DeployPipelineTool
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_deploy_pipeline_writes_pipeline_yaml(tmp_path):
    scope = _scope()
    tool = DeployPipelineTool(scope=scope, deployment_plugin=None, workspace=tmp_path)

    with patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc"):
        result = await tool.execute(
            pipeline_name="hourly-classify",
            schedule="0 * * * *",
            steps=["fetch", "classify", "alert"],
        )

    pipeline_yaml = tmp_path / "test_proj" / "pipeline" / "pipeline.yaml"
    assert pipeline_yaml.exists()
    config = yaml.safe_load(pipeline_yaml.read_text())
    assert config["pipeline_name"] == "hourly-classify"
    assert config["schedule"] == "0 * * * *"
    assert config["steps"] == ["fetch", "classify", "alert"]
    assert "pipeline.yaml" in result or "hourly-classify" in result


@pytest.mark.asyncio
async def test_deploy_pipeline_calls_deployment_plugin(tmp_path):
    scope = _scope()
    plugin = MagicMock()
    plugin.deploy_pipeline = AsyncMock(return_value="Deployed successfully")
    tool = DeployPipelineTool(scope=scope, deployment_plugin=plugin, workspace=tmp_path)

    with patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc"):
        result = await tool.execute(
            pipeline_name="daily-report",
            schedule="0 9 * * *",
            steps=["generate", "send"],
        )

    plugin.deploy_pipeline.assert_called_once_with(
        "test_proj",
        {"pipeline_name": "daily-report", "schedule": "0 9 * * *", "steps": ["generate", "send"]},
    )
    assert "Deployed" in result


@pytest.mark.asyncio
async def test_deploy_pipeline_updates_scouts_registry(tmp_path):
    scope = _scope()
    proj_dir = tmp_path / "test_proj"
    proj_dir.mkdir(parents=True)
    registry = proj_dir / "SCOUTS_REGISTRY.md"
    registry.write_text("# Scout Registry\n\n## Scouts\n(none)\n", encoding="utf-8")

    tool = DeployPipelineTool(scope=scope, deployment_plugin=None, workspace=tmp_path)
    with patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc"):
        await tool.execute(
            pipeline_name="hourly-classify",
            schedule="0 * * * *",
            steps=["fetch", "classify"],
        )

    content = registry.read_text(encoding="utf-8")
    assert "hourly-classify" in content
    assert "## Pipeline" in content


# ---------------------------------------------------------------------------
# ApproveChangeTool
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_approve_change_updates_status_to_applied():
    scope = _scope()
    tool = ApproveChangeTool(scope=scope)
    tool._review_service.review_change = AsyncMock(
        return_value=ChangeReviewResult(
            change_id=42,
            status="applied",
            message="Change #42 approved and applied.",
            commit_hash="abc1234",
            affected_paths=("config.yaml",),
        )
    )

    result = await tool.execute(change_id=42, approved=True, comment="LGTM")

    tool._review_service.review_change.assert_awaited_once_with(
        change_id=42,
        approved=True,
        approved_by=scope.agent_id,
        comment="LGTM",
    )
    assert "applied" in result
    assert "42" in result


@pytest.mark.asyncio
async def test_approve_change_updates_status_to_rejected():
    scope = _scope()
    tool = ApproveChangeTool(scope=scope)
    tool._review_service.review_change = AsyncMock(
        return_value=ChangeReviewResult(
            change_id=7,
            status="rejected",
            message="Change #7 rejected.",
        )
    )

    result = await tool.execute(change_id=7, approved=False)

    tool._review_service.review_change.assert_awaited_once_with(
        change_id=7,
        approved=False,
        approved_by=scope.agent_id,
        comment=None,
    )
    assert "rejected" in result
    assert "7" in result


@pytest.mark.asyncio
async def test_approve_change_handles_db_error():
    scope = _scope()
    tool = ApproveChangeTool(scope=scope)
    tool._review_service.review_change = AsyncMock(side_effect=RuntimeError("DB unavailable"))

    result = await tool.execute(change_id=99, approved=True)
    assert "Failed" in result or "99" in result


@pytest.mark.asyncio
async def test_approve_change_includes_comment():
    scope = _scope()
    tool = ApproveChangeTool(scope=scope)
    tool._review_service.review_change = AsyncMock(
        return_value=ChangeReviewResult(
            change_id=1,
            status="applied",
            message="Change #1 approved and applied. PM comment: Approved after review",
        )
    )

    result = await tool.execute(change_id=1, approved=True, comment="Approved after review")
    assert "Approved after review" in result


# ---------------------------------------------------------------------------
# GetPipelineStatusTool
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_pipeline_status_with_plugin():
    scope = _scope()
    plugin = MagicMock()
    plugin.get_pipeline_status = AsyncMock(
        return_value={
            "containers": [
                {"name": "pipeline-test_proj-hourly", "status": "running", "id": "abc123"},
            ]
        }
    )
    tool = GetPipelineStatusTool(scope=scope, deployment_plugin=plugin)

    result = await tool.execute()

    plugin.get_pipeline_status.assert_called_once_with("test_proj")
    assert "pipeline-test_proj-hourly" in result
    assert "running" in result


@pytest.mark.asyncio
async def test_get_pipeline_status_without_plugin():
    scope = _scope()
    tool = GetPipelineStatusTool(scope=scope, deployment_plugin=None)

    result = await tool.execute()
    assert "No deployment plugin" in result or "Cannot check" in result


@pytest.mark.asyncio
async def test_get_pipeline_status_no_containers():
    scope = _scope()
    plugin = MagicMock()
    plugin.get_pipeline_status = AsyncMock(return_value={"containers": []})
    tool = GetPipelineStatusTool(scope=scope, deployment_plugin=plugin)

    result = await tool.execute()
    assert "No deployed pipelines" in result or "not found" in result.lower()


@pytest.mark.asyncio
async def test_get_pipeline_status_with_kubernetes_workloads():
    scope = _scope()
    plugin = MagicMock()
    plugin.get_pipeline_status = AsyncMock(
        return_value={
            "workloads": [
                {
                    "name": "oh-pipeline-test-proj",
                    "kind": "CronJob",
                    "status": "scheduled",
                    "id": "oh-pipeline-test-proj",
                }
            ]
        }
    )
    tool = GetPipelineStatusTool(scope=scope, deployment_plugin=plugin)

    result = await tool.execute()

    assert "CronJob" in result
    assert "scheduled" in result


# ---------------------------------------------------------------------------
# _git_commit helper
# ---------------------------------------------------------------------------


def test_git_commit_returns_none_when_not_a_git_repo(tmp_path):
    from hive.agent.tools.keeper_tools import _git_commit

    # tmp_path is not a git repo, so commit should return None gracefully
    result = _git_commit(tmp_path, "test commit")
    assert result is None
