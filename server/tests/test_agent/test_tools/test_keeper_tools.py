"""Tests for Keeper tools — create_scout, install_skill, update_config, etc."""

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import yaml

from hive.agent.scope import AgentScope
from hive.agent.tools.keeper_tools import (
    CreateScoutTool,
    InstallSkillTool,
    NotifyPmTool,
    QueryDataTool,
    UpdateConfigTool,
)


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
    tool.db.query = AsyncMock(side_effect=lambda table, **_: (
        [] if table in ("groups", "agents") else [{"id": channel_id}]
    ))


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
            else [] if table == "agents"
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

    # Create group config
    group_dir = tmp_path / "test_proj" / "groups" / "oc_g1"
    group_dir.mkdir(parents=True)
    config = {
        "group": {"id": "oc_g1", "name": "Test", "type": "internal"},
        "scout": {"role": "assistant"},
        "installed_skills": [],
    }
    (group_dir / "config.yaml").write_text(yaml.dump(config), encoding="utf-8")

    # Create a skills directory entry
    skill_dir = tmp_path.parent / "skills" / "classifiers" / "intent-classifier-hybrid"
    skill_dir.mkdir(parents=True, exist_ok=True)

    tool = InstallSkillTool(scope=scope, workspace=tmp_path)

    with patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc1234"):
        with patch.object(Path, "rglob", return_value=[skill_dir]):
            result = await tool.execute(
                group_id="oc_g1",
                skill_name="intent-classifier-hybrid",
            )

    updated = yaml.safe_load((group_dir / "config.yaml").read_text())
    installed = [s if isinstance(s, str) else s["name"] for s in updated["installed_skills"]]
    assert "intent-classifier-hybrid" in installed
    assert "installed" in result.lower() or "intent" in result


@pytest.mark.asyncio
async def test_install_skill_prevents_duplicate(tmp_path):
    scope = _scope()
    group_dir = tmp_path / "test_proj" / "groups" / "oc_g1"
    group_dir.mkdir(parents=True)
    config = {
        "group": {"id": "oc_g1"},
        "scout": {"role": "x"},
        "installed_skills": ["intent-classifier-hybrid"],
    }
    (group_dir / "config.yaml").write_text(yaml.dump(config), encoding="utf-8")

    tool = InstallSkillTool(scope=scope, workspace=tmp_path)
    with patch.object(Path, "rglob", return_value=[tmp_path]):
        result = await tool.execute(group_id="oc_g1", skill_name="intent-classifier-hybrid")

    assert "already installed" in result


@pytest.mark.asyncio
async def test_install_skill_missing_group(tmp_path):
    scope = _scope()
    tool = InstallSkillTool(scope=scope, workspace=tmp_path)
    with patch.object(Path, "rglob", return_value=[tmp_path]):
        result = await tool.execute(group_id="nonexistent", skill_name="some-skill")
    assert "not found" in result.lower() or "Create" in result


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
    tool.db.query = AsyncMock(return_value=[
        {"processed": False, "raw_content": "test feedback"},
        {"processed": True, "raw_content": "handled"},
    ])

    result = await tool.execute(query_type="feedback_count")
    assert "Total feedback: 2" in result
    assert "Unprocessed: 1" in result


@pytest.mark.asyncio
async def test_query_data_unprocessed(tmp_path):
    scope = _scope()
    tool = QueryDataTool(scope=scope)
    tool.db.query = AsyncMock(return_value=[
        {"processed": False, "raw_content": "negative feedback", "created_at": "2026-03-22"},
    ])

    result = await tool.execute(query_type="unprocessed_feedback")
    assert "negative feedback" in result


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
