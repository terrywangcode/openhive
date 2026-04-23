"""Tests for Scout tools — run_skill, send_message, record_signal."""

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from hive.agent.scope import AgentScope
from hive.agent.tools.base import TOOL_REGISTRY
from hive.agent.tools.scout_tools import RecordSignalTool, RunSkillTool, SendMessageTool


def _scope() -> AgentScope:
    return AgentScope(
        project_id="test_proj",
        group_id="oc_group_001",
        agent_id="scout:test_proj:oc_group_001",
    )


# ---------------------------------------------------------------------------
# TOOL_REGISTRY registration
# ---------------------------------------------------------------------------


def test_scout_tools_registered():
    import hive.agent.tools.scout_tools  # noqa: F401

    assert "run_skill" in TOOL_REGISTRY
    assert "send_message" in TOOL_REGISTRY
    assert "record_signal" in TOOL_REGISTRY


def test_scout_tools_schema_valid():
    import hive.agent.tools.scout_tools  # noqa: F401

    scope = _scope()
    for name in ("run_skill", "send_message", "record_signal"):
        instance = TOOL_REGISTRY[name](scope=scope)
        schema = instance.parameters_schema()
        assert schema["type"] == "object"


# ---------------------------------------------------------------------------
# RunSkillTool
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_run_skill_delegates_to_pipeline():
    scope = _scope()
    pipeline_mock = MagicMock()
    pipeline_mock.run_skill = AsyncMock(return_value={"reply": "23 items", "error": None})

    tool = RunSkillTool(
        scope=scope,
        pipeline=pipeline_mock,
        installed_skills=[
            {
                "name": "data-query-basic",
                "version": "2.1.0",
                "source": "project-local",
                "config": {"threshold": 0.8},
            }
        ],
    )
    result = await tool.execute(
        skill_name="data-query-basic",
        input_data={"message": "今天多少条", "config": {"mode": "fast"}},
    )

    pipeline_mock.run_skill.assert_called_once_with(
        skill_name="data-query-basic",
        input_data={"message": "今天多少条", "config": {"threshold": 0.8, "mode": "fast"}},
        scope=scope,
        version="2.1.0",
        provenance="project-local",
        tool_use_id=None,
    )
    parsed = json.loads(result)
    assert parsed["reply"] == "23 items"


@pytest.mark.asyncio
async def test_run_skill_rejects_uninstalled_skill_without_starting_pipeline():
    scope = _scope()
    pipeline_mock = MagicMock()
    pipeline_mock.run_skill = AsyncMock()

    tool = RunSkillTool(scope=scope, pipeline=pipeline_mock, installed_skills=[])

    result = await tool.execute(
        skill_name="data-query-basic",
        input_data={"message": "today"},
    )

    pipeline_mock.run_skill.assert_not_called()
    assert "Policy denied" in result
    assert "not installed" in result


@pytest.mark.asyncio
async def test_run_skill_lazy_creates_pipeline():
    """When no pipeline is injected, execute() creates a SkillPipeline on first call."""
    from unittest.mock import patch

    scope = _scope()
    tool = RunSkillTool(
        scope=scope,
        pipeline=None,
        installed_skills=[{"name": "x", "version": "1.0.0"}],
    )
    assert tool._pipeline is None

    fake_pipeline = MagicMock()
    fake_pipeline.run_skill = AsyncMock(return_value={"error": None})

    # SkillPipeline is imported inside execute(), so patch hive.skills.pipeline.SkillPipeline
    with patch("hive.skills.pipeline.SkillPipeline", return_value=fake_pipeline):
        await tool.execute(skill_name="x", input_data={})

    # After first call the lazy-created pipeline should be set
    assert tool._pipeline is not None


@pytest.mark.asyncio
async def test_run_skill_executes_project_local_promoted_skill(tmp_path: Path):
    project_root = tmp_path / "test_proj"
    promoted_dir = project_root / "skills" / "promoted" / "data-cleaner"
    (promoted_dir / "scripts").mkdir(parents=True)
    (promoted_dir / "SKILL.md").write_text(
        "---\nname: data-cleaner\nversion: 3.0.0\ndescription: local\nskill_type: handler\n---\n",
        encoding="utf-8",
    )
    (promoted_dir / "scripts" / "run.py").write_text(
        "import json, sys\n"
        "payload = json.loads(sys.stdin.read())\n"
        "print(json.dumps({'version': '3.0.0', 'config': payload.get('config', {}), 'error': None}))\n",
        encoding="utf-8",
    )

    tool = RunSkillTool(
        scope=_scope(),
        installed_skills=[
            {
                "name": "data-cleaner",
                "version": "3.0.0",
                "source": "project-local",
                "config": {"threshold": 0.9},
            }
        ],
        workspace=tmp_path,
    )

    result = await tool.execute(skill_name="data-cleaner", input_data={"message": "clean this"})

    payload = json.loads(result)
    assert payload["version"] == "3.0.0"
    assert payload["config"]["threshold"] == 0.9


@pytest.mark.asyncio
async def test_run_skill_refreshes_room_skill_assignments_from_group_config(tmp_path: Path):
    project_root = tmp_path / "test_proj"
    group_dir = project_root / "groups" / "oc_group_001"
    group_dir.mkdir(parents=True)
    (group_dir / "config.yaml").write_text(
        "installed_skills:\n"
        "  - name: data-query-basic\n"
        "    version: 1.0.0\n"
        "    source: builtin\n",
        encoding="utf-8",
    )

    scope = _scope()
    pipeline_mock = MagicMock()
    pipeline_mock.run_skill = AsyncMock(return_value={"reply": "fresh config", "error": None})
    tool = RunSkillTool(
        scope=scope,
        pipeline=pipeline_mock,
        installed_skills=[],
        workspace=tmp_path,
    )

    result = await tool.execute(
        skill_name="data-query-basic",
        input_data={"message": "today"},
    )

    pipeline_mock.run_skill.assert_called_once_with(
        skill_name="data-query-basic",
        input_data={"message": "today"},
        scope=scope,
        version="1.0.0",
        provenance="builtin",
        tool_use_id=None,
    )
    parsed = json.loads(result)
    assert parsed["reply"] == "fresh config"


# ---------------------------------------------------------------------------
# SendMessageTool
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_send_message_calls_feishu():
    scope = _scope()
    feishu = MagicMock()
    feishu.send_text = AsyncMock()

    tool = SendMessageTool(scope=scope, feishu_client=feishu)
    result = await tool.execute(text="Hello group!")

    feishu.send_text.assert_awaited_once_with("oc_group_001", "Hello group!", thread_id=None)
    assert "sent" in result.lower() or "oc_group_001" in result


@pytest.mark.asyncio
async def test_send_message_without_client_logs_only():
    scope = _scope()
    tool = SendMessageTool(scope=scope, feishu_client=None)
    result = await tool.execute(text="test message")
    assert "test message" in result


@pytest.mark.asyncio
async def test_send_message_accepts_provider_neutral_im_adapter():
    scope = _scope()
    adapter = MagicMock()
    adapter.send_text = AsyncMock()

    tool = SendMessageTool(scope=scope, im_adapter=adapter)
    await tool.execute(text="Hello from adapter")

    adapter.send_text.assert_awaited_once_with("oc_group_001", "Hello from adapter", thread_id=None)


@pytest.mark.asyncio
async def test_send_message_preserves_bound_thread_context():
    scope = _scope()
    adapter = MagicMock()
    adapter.send_text = AsyncMock()

    tool = SendMessageTool(scope=scope, im_adapter=adapter)
    tool.bind_channel_context(thread_id="tg-thread-7")
    await tool.execute(text="Hello thread")

    adapter.send_text.assert_awaited_once_with("oc_group_001", "Hello thread", thread_id="tg-thread-7")


@pytest.mark.asyncio
async def test_send_message_no_group_id_returns_error():
    scope = AgentScope(project_id="proj", agent_id="scout:proj:none")  # no group_id
    tool = SendMessageTool(scope=scope)
    result = await tool.execute(text="hi")
    assert "Error" in result or "group_id" in result


@pytest.mark.asyncio
async def test_send_message_feishu_error_returns_error_string():
    scope = _scope()
    feishu = MagicMock()
    feishu.send_text = AsyncMock(side_effect=Exception("network error"))

    tool = SendMessageTool(scope=scope, feishu_client=feishu)
    result = await tool.execute(text="hi")
    assert "Failed" in result or "error" in result.lower()


# ---------------------------------------------------------------------------
# RecordSignalTool
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_record_signal_inserts_to_db():
    scope = _scope()
    tool = RecordSignalTool(scope=scope)
    tool.db.insert = AsyncMock(return_value={})

    result = await tool.execute(
        raw_content="漏了几条负面",
        signal_type="miss",
        severity="medium",
        sender_id="ou_alice",
        sender_name="Alice",
    )

    tool.db.insert.assert_called_once()
    call_args = tool.db.insert.call_args
    assert call_args[0][0] == "signal_queue"
    assert call_args[1]["raw_content"] == "漏了几条负面"
    assert call_args[1]["signal_type"] == "miss"
    assert call_args[1]["processed"] is False
    assert "recorded" in result.lower() or "signal" in result.lower()


@pytest.mark.asyncio
async def test_record_signal_defaults():
    scope = _scope()
    tool = RecordSignalTool(scope=scope)
    tool.db.insert = AsyncMock(return_value={})

    await tool.execute(raw_content="something wrong")

    call_kwargs = tool.db.insert.call_args[1]
    assert call_kwargs["signal_type"] == "unclassified"
    assert call_kwargs["severity"] == "medium"


@pytest.mark.asyncio
async def test_record_signal_handles_db_error():
    scope = _scope()
    tool = RecordSignalTool(scope=scope)
    tool.db.insert = AsyncMock(side_effect=RuntimeError("DB unavailable"))

    result = await tool.execute(raw_content="test")
    assert "Failed" in result or "error" in result.lower()
