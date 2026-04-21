"""Tests for Keeper tools — create_scout, install_skill, update_config, etc."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import yaml

from hive.agent.scope import AgentScope
from hive.agent.tools.keeper_tools import (
    CreateScoutTool,
    InstallSkillTool,
    NotifyPmTool,
    ProposeFeedbackChangesTool,
    QueryDataTool,
    UpdateConfigTool,
)
from hive.plugins.base import ChangeProposal
from hive.skills.registry import SkillRegistry


def _scope(project_id: str = "test_proj") -> AgentScope:
    return AgentScope(project_id=project_id, agent_id=f"keeper:{project_id}")


# ---------------------------------------------------------------------------
# CreateScoutTool
# ---------------------------------------------------------------------------


def _mock_db_new_group(tool, channel_id: str = "ch_001") -> None:
    """Set up ScopedDB mocks for a fresh create_scout (no existing records)."""
    tool.db.insert = AsyncMock(return_value={})
    tool.db.get_by_id = AsyncMock(return_value=None)
    # query("groups", chat_id=...) → empty list (no existing group)
    # query("agents", ...) → empty list (no existing agent)
    # query("project_channels") → single channel
    tool.db.query = AsyncMock(
        side_effect=lambda table, **_: [] if table in ("groups", "agents") else [{"id": channel_id}]
    )


@pytest.mark.asyncio
async def test_create_scout_writes_files(tmp_path):
    scope = _scope()
    tool = CreateScoutTool(scope=scope, workspace=tmp_path)
    _mock_db_new_group(tool)

    result = await tool.execute(
        group_id="oc_group_001",
        group_name="内部群",
        group_type="internal",
        role_description="You are the internal group assistant.",
    )

    # config.yaml must exist
    config_path = tmp_path / "test_proj" / "groups" / "oc_group_001" / "config.yaml"
    assert config_path.exists()
    config = yaml.safe_load(config_path.read_text())
    assert config["group"]["id"] == "oc_group_001"
    assert config["scout"]["role"] == "You are the internal group assistant."

    # MEMORY.md must exist
    memory_path = tmp_path / "test_proj" / "groups" / "oc_group_001" / "MEMORY.md"
    assert memory_path.exists()

    # SCOUTS_REGISTRY.md must be updated
    registry_path = tmp_path / "test_proj" / "SCOUTS_REGISTRY.md"
    registry_text = registry_path.read_text()
    assert "oc_group_001" in registry_text
    assert "内部群" in registry_text

    assert "created" in result.lower() or "Scout" in result


@pytest.mark.asyncio
async def test_create_scout_calls_db_insert(tmp_path):
    scope = _scope()
    tool = CreateScoutTool(scope=scope, workspace=tmp_path)
    _mock_db_new_group(tool, channel_id="ch_abc")

    await tool.execute(
        group_id="oc_g2",
        group_name="客户群",
        group_type="client",
        role_description="Client assistant.",
    )

    # Must insert both the groups row AND an agents row
    assert tool.db.insert.await_count == 2
    calls = tool.db.insert.call_args_list
    tables = [c[0][0] for c in calls]
    assert "groups" in tables
    assert "agents" in tables

    # The groups insert must store chat_id (NOT use chat_id as PK)
    group_call = next(c for c in calls if c[0][0] == "groups")
    assert group_call[1]["chat_id"] == "oc_g2"
    assert group_call[1]["channel_id"] == "ch_abc"
    assert "id" in group_call[1]  # UUID PK present
    assert group_call[1]["id"] != "oc_g2"  # PK must differ from chat_id

    # The agents insert must carry the group UUID as agent_id (not chat_id)
    agent_call = next(c for c in calls if c[0][0] == "agents")
    group_call = next(c for c in calls if c[0][0] == "groups")
    group_uuid = group_call[1]["id"]
    assert agent_call[1]["id"] == f"scout:test_proj:{group_uuid}"
    assert agent_call[1]["role"] == "scout"
    assert agent_call[1]["group_id"] == "oc_g2"


@pytest.mark.asyncio
async def test_create_scout_idempotent_returns_friendly_message(tmp_path):
    """create_scout returns a friendly message when both group AND agent record already exist."""
    scope = _scope()
    tool = CreateScoutTool(scope=scope, workspace=tmp_path)
    tool.db.insert = AsyncMock(return_value={})
    tool.db.get_by_id = AsyncMock(
        return_value={"id": "scout:test_proj:oc_group_001"}  # agent lookup → exists
    )
    # query("groups", chat_id=...) → existing row
    tool.db.query = AsyncMock(
        side_effect=lambda table, **_: (
            [{"id": "uuid_abc", "chat_id": "oc_group_001", "name": "内部群"}]
            if table == "groups"
            else [{"id": "ch_001"}]
        )
    )

    result = await tool.execute(
        group_id="oc_group_001",
        group_name="内部群",
        group_type="internal",
        role_description="You are the internal group assistant.",
    )

    tool.db.insert.assert_not_awaited()
    assert "already exists" in result.lower()
    assert "oc_group_001" in result


@pytest.mark.asyncio
async def test_create_scout_recovers_missing_agent_record(tmp_path):
    """create_scout inserts only the agents record when group exists but agent is missing."""
    scope = _scope()
    tool = CreateScoutTool(scope=scope, workspace=tmp_path)
    tool.db.insert = AsyncMock(return_value={})
    tool.db.get_by_id = AsyncMock(return_value=None)  # unused but kept for safety
    # query("groups", chat_id=...) → existing group row
    # query("agents", ...) → empty (agent record missing — recovery path)
    # query("project_channels") → single channel
    tool.db.query = AsyncMock(
        side_effect=lambda table, **_: (
            [{"id": "uuid_abc", "chat_id": "oc_group_001", "name": "内部群"}]
            if table == "groups"
            else []
            if table == "agents"
            else [{"id": "ch_001"}]
        )
    )

    result = await tool.execute(
        group_id="oc_group_001",
        group_name="内部群",
        group_type="internal",
        role_description="You are the internal group assistant.",
    )

    # Only the agents record is inserted (recovery path, no files re-written)
    tool.db.insert.assert_awaited_once()
    assert tool.db.insert.call_args[0][0] == "agents"
    assert "registered" in result.lower()


# ---------------------------------------------------------------------------
# InstallSkillTool
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_install_skill_updates_config(tmp_path):
    scope = _scope()

    project_dir = tmp_path / "test_proj"
    project_dir.mkdir(parents=True, exist_ok=True)
    (project_dir / "config.yaml").write_text(
        yaml.dump(
            {
                "project": {"id": "test_proj"},
                "skill_policy": {
                    "install_grants": {
                        "pm": {
                            "scout": {
                                "allow_any": False,
                                "allow_override": False,
                                "allowed_skills": ["intent-classifier-hybrid"],
                            }
                        }
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    # Create group config
    group_dir = project_dir / "groups" / "oc_g1"
    group_dir.mkdir(parents=True)
    config = {
        "group": {"id": "oc_g1", "name": "Test", "type": "internal"},
        "scout": {"role": "assistant"},
        "installed_skills": [],
    }
    (group_dir / "config.yaml").write_text(yaml.dump(config), encoding="utf-8")

    # Create a skills directory entry
    skill_dir = tmp_path / "intent-classifier-hybrid"
    (skill_dir / "scripts").mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: intent-classifier-hybrid\nversion: 1.0.0\ndescription: x\nskill_type: handler\n---\n",
        encoding="utf-8",
    )
    (skill_dir / "scripts" / "run.py").write_text("print('ok')\n", encoding="utf-8")

    tool = InstallSkillTool(scope=scope, workspace=tmp_path)

    with patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc1234"):
        with patch(
            "hive.agent.tools.keeper_tools.SkillRegistry.for_project",
            return_value=SkillRegistry(skills_root=tmp_path),
        ):
            result = await tool.execute(
                group_id="oc_g1",
                target_agent_id="scout:test_proj:oc_g1",
                skill_name="intent-classifier-hybrid",
            )

    updated = yaml.safe_load((group_dir / "config.yaml").read_text())
    installed = [s if isinstance(s, str) else s["name"] for s in updated["installed_skills"]]
    assert "intent-classifier-hybrid" in installed
    assert "installed" in result.lower() or "intent" in result


@pytest.mark.asyncio
async def test_install_skill_reinstalls_matching_runtime_name(tmp_path):
    scope = _scope()
    project_dir = tmp_path / "test_proj"
    project_dir.mkdir(parents=True, exist_ok=True)
    (project_dir / "config.yaml").write_text(
        yaml.dump(
            {
                "project": {"id": "test_proj"},
                "skill_policy": {
                    "install_grants": {
                        "pm": {
                            "scout": {
                                "allow_any": False,
                                "allow_override": False,
                                "allowed_skills": ["intent-classifier-hybrid"],
                            }
                        }
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    group_dir = tmp_path / "test_proj" / "groups" / "oc_g1"
    group_dir.mkdir(parents=True)
    config = {
        "group": {"id": "oc_g1"},
        "scout": {"role": "x"},
        "installed_skills": ["intent-classifier-hybrid"],
    }
    (group_dir / "config.yaml").write_text(yaml.dump(config), encoding="utf-8")
    skill_dir = tmp_path / "intent-classifier-hybrid"
    (skill_dir / "scripts").mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: intent-classifier-hybrid\nversion: 1.0.0\ndescription: x\nskill_type: handler\n---\n",
        encoding="utf-8",
    )
    (skill_dir / "scripts" / "run.py").write_text("print('ok')\n", encoding="utf-8")

    tool = InstallSkillTool(scope=scope, workspace=tmp_path)
    with patch(
        "hive.agent.tools.keeper_tools.SkillRegistry.for_project",
        return_value=SkillRegistry(skills_root=tmp_path),
    ):
        result = await tool.execute(
            group_id="oc_g1",
            target_agent_id="scout:test_proj:oc_g1",
            skill_name="intent-classifier-hybrid",
        )

    assert "reinstalled" in result


@pytest.mark.asyncio
async def test_install_skill_missing_group(tmp_path):
    scope = _scope()
    tool = InstallSkillTool(scope=scope, workspace=tmp_path)
    with patch(
        "hive.agent.tools.keeper_tools.SkillRegistry.for_project",
        return_value=SkillRegistry(skills_root=tmp_path),
    ):
        result = await tool.execute(group_id="nonexistent", skill_name="some-skill")
    assert "not found" in result.lower() or "Create" in result


@pytest.mark.asyncio
async def test_install_skill_honors_project_skill_policy_allowlist(tmp_path):
    scope = _scope()

    project_dir = tmp_path / "test_proj"
    group_dir = project_dir / "groups" / "oc_g1"
    group_dir.mkdir(parents=True)
    project_config = {
        "project": {"id": "test_proj"},
        "skill_policy": {
            "install_grants": {
                "pm": {
                    "scout": {
                        "allow_any": False,
                        "allow_override": False,
                        "allowed_skills": ["allowed-skill"],
                    }
                }
            }
        },
    }
    (project_dir / "config.yaml").write_text(yaml.dump(project_config), encoding="utf-8")
    (group_dir / "config.yaml").write_text(
        yaml.dump({"group": {"id": "oc_g1"}, "scout": {"role": "x"}, "installed_skills": []}),
        encoding="utf-8",
    )

    skill_dir = project_dir / "skills" / "promoted" / "blocked-skill"
    (skill_dir / "scripts").mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: blocked-skill\nversion: 1.0.0\ndescription: x\nskill_type: handler\n"
        "compatible_agent_roles:\n  - scout\n---\n",
        encoding="utf-8",
    )
    (skill_dir / "scripts" / "run.py").write_text("print('ok')\n", encoding="utf-8")

    tool = InstallSkillTool(scope=scope, workspace=tmp_path)

    result = await tool.execute(group_id="oc_g1", skill_name="blocked-skill", source="project-local")

    assert "Policy denied" in result
    assert "allowed-skill" in result


# ---------------------------------------------------------------------------
# UpdateConfigTool
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_update_config_sets_nested_key(tmp_path):
    scope = _scope()
    proj_dir = tmp_path / "test_proj"
    proj_dir.mkdir(parents=True)
    config = {"project": {"id": "test_proj"}, "business_config": {"alert": {"enabled": False}}}
    (proj_dir / "config.yaml").write_text(yaml.dump(config), encoding="utf-8")

    tool = UpdateConfigTool(scope=scope, workspace=tmp_path)
    with patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc"):
        result = await tool.execute(
            key_path="business_config.alert.enabled",
            value=True,
            reason="Enable alerts for testing",
        )

    updated = yaml.safe_load((proj_dir / "config.yaml").read_text())
    assert updated["business_config"]["alert"]["enabled"] is True
    assert "updated" in result.lower() or "Config" in result


@pytest.mark.asyncio
async def test_update_config_missing_project(tmp_path):
    scope = _scope()
    tool = UpdateConfigTool(scope=scope, workspace=tmp_path)
    result = await tool.execute(key_path="some.key", value="val", reason="test")
    assert "not found" in result.lower()


# ---------------------------------------------------------------------------
# QueryDataTool
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_query_data_feedback_count(tmp_path):
    scope = _scope()
    tool = QueryDataTool(scope=scope)
    tool.db.query = AsyncMock(
        return_value=[
            {"processed": False, "raw_content": "test feedback"},
            {"processed": True, "raw_content": "handled"},
        ]
    )

    result = await tool.execute(query_type="feedback_count")
    assert "Total feedback: 2" in result
    assert "Unprocessed: 1" in result


@pytest.mark.asyncio
async def test_query_data_unprocessed(tmp_path):
    scope = _scope()
    tool = QueryDataTool(scope=scope)
    tool.db.query = AsyncMock(
        return_value=[
            {"processed": False, "raw_content": "repeated workflow failure", "created_at": "2026-03-22"},
        ]
    )

    result = await tool.execute(query_type="unprocessed_feedback")
    assert "repeated workflow failure" in result


@pytest.mark.asyncio
async def test_propose_feedback_changes_persists_pending_proposals():
    scope = _scope()
    plugin = MagicMock()
    plugin.on_feedback_event = AsyncMock(
        return_value=[
            ChangeProposal(
                change_type="config_update",
                description="Lower classifier threshold after repeated miss reports.",
                diff_content="confidence_threshold: 0.80 -> 0.75",
                risk_level="low",
                auto_apply=False,
                metadata={
                    "trigger": "miss_reports",
                    "sample_feedback": ["Message A"],
                    "application": {
                        "type": "config_update",
                        "key_path": "business_config.classification.confidence_threshold",
                        "delta": -0.05,
                        "minimum": 0.0,
                        "maximum": 1.0,
                    },
                },
            )
        ]
    )
    plugin.run_shadow_test = AsyncMock(
        return_value={
            "passed": True,
            "report": "Shadow test passed.",
            "confidence": 0.92,
        }
    )

    tool = ProposeFeedbackChangesTool(scope=scope, evolution_plugin=plugin)
    feedback_rows = [
        {
            "id": 11,
            "raw_content": "Message A",
            "feedback_type": "miss",
            "processed": False,
            "created_at": "2026-04-13T08:00:00Z",
        },
        {
            "id": 12,
            "raw_content": "Message B",
            "feedback_type": "miss",
            "processed": False,
            "created_at": "2026-04-13T08:05:00Z",
        },
        {
            "id": 13,
            "raw_content": "Message C",
            "feedback_type": "miss",
            "processed": False,
            "created_at": "2026-04-13T08:10:00Z",
        },
    ]
    tool.db.query = AsyncMock(side_effect=[feedback_rows, []])
    tool.db.insert = AsyncMock(return_value={"id": 101})
    tool.db.update_one = AsyncMock(return_value=None)

    result = await tool.execute(limit=20)

    plugin.on_feedback_event.assert_awaited_once_with("test_proj", feedback_rows)
    tool.db.insert.assert_awaited_once()
    insert_kwargs = tool.db.insert.await_args.kwargs
    assert insert_kwargs["status"] == "pending"
    assert insert_kwargs["proposal_risk_level"] == "low"
    assert insert_kwargs["proposal_application_safe"] is True
    assert insert_kwargs["proposal_metadata"]["trigger"] == "miss_reports"
    assert insert_kwargs["proposal_metadata"]["source_feedback_ids"] == [11, 12, 13]
    assert "batch_signature" in insert_kwargs["proposal_metadata"]
    assert insert_kwargs["shadow_test_result"]["passed"] is True
    assert tool.db.update_one.await_count == 3
    assert "persisted 1 proposal" in result


@pytest.mark.asyncio
async def test_propose_feedback_changes_returns_clear_message_when_batch_is_empty():
    scope = _scope()
    plugin = MagicMock()
    plugin.on_feedback_event = AsyncMock(return_value=[])

    tool = ProposeFeedbackChangesTool(scope=scope, evolution_plugin=plugin)
    tool.db.query = AsyncMock(return_value=[])
    tool.db.insert = AsyncMock(return_value={})
    tool.db.update_one = AsyncMock(return_value=None)

    result = await tool.execute()

    assert result == "No feedback available for proposal analysis."
    tool.db.insert.assert_not_awaited()
    tool.db.update_one.assert_not_awaited()


@pytest.mark.asyncio
async def test_propose_feedback_changes_refuses_when_no_evolution_plugin_is_configured():
    scope = _scope()
    tool = ProposeFeedbackChangesTool(scope=scope, evolution_plugin=None)
    tool.db.query = AsyncMock(
        return_value=[
            {
                "id": 11,
                "raw_content": "Message A",
                "feedback_type": "miss",
                "processed": False,
                "created_at": "2026-04-13T08:00:00Z",
            }
        ]
    )
    tool.db.insert = AsyncMock(return_value={})
    tool.db.update_one = AsyncMock(return_value=None)

    result = await tool.execute()

    assert "No evolution plugin configured" in result
    tool.db.insert.assert_not_awaited()
    tool.db.update_one.assert_not_awaited()


# ---------------------------------------------------------------------------
# NotifyPmTool
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_notify_pm_with_plugin():
    scope = _scope()
    plugin = MagicMock()
    plugin.notify_pm = AsyncMock(return_value="msg_id_123")
    tool = NotifyPmTool(scope=scope, notification_plugin=plugin)

    result = await tool.execute(message="Pipeline failed on project test_proj")
    plugin.notify_pm.assert_called_once_with("test_proj", "Pipeline failed on project test_proj")
    assert "sent" in result.lower() or "notif" in result.lower()


@pytest.mark.asyncio
async def test_notify_pm_without_plugin_logs_only():
    scope = _scope()
    tool = NotifyPmTool(scope=scope, notification_plugin=None)
    result = await tool.execute(message="Hello PM")
    assert "Hello PM" in result
