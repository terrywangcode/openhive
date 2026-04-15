"""Scenario 2 — Scout receives message → calls skill → writes feedback.

Layer 1: Direct tool.execute() tests with real filesystem and mocked DB.
Layer 2: agent.run() with real tool dispatch for the full skill chain.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from hive.agent.scope import AgentScope
from hive.agent.tools.scout_tools import (
    RunSkillTool,
    SendMessageTool,
    WriteFeedbackTool,
)

from .conftest import (
    StatefulDBMock,
    install_skill_stub,
    text_response,
    tool_response,
)


def _scout_scope(
    project_id: str = "test_proj",
    group_id: str = "oc_github_001",
) -> AgentScope:
    return AgentScope(
        project_id=project_id,
        group_id=group_id,
        agent_id=f"scout:{project_id}:{group_id}",
    )


# ---------------------------------------------------------------------------
# Layer 1 — WriteFeedbackTool
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
class TestWriteFeedbackTool:
    """Direct tool.execute() tests for WriteFeedbackTool."""

    async def test_write_feedback_inserts_to_db(self):
        scope = _scout_scope()
        tool = WriteFeedbackTool(scope=scope)
        tool.db = StatefulDBMock(scope)

        result = await tool.execute(
            raw_content="Issue #342: skill install fails",
            feedback_type="issue_report",
            severity="high",
            sender_name="github-user-abc",
        )

        assert "recorded" in result.lower()
        rows = tool.db.tables["feedback_queue"]
        assert len(rows) == 1
        assert rows[0]["raw_content"] == "Issue #342: skill install fails"
        assert rows[0]["feedback_type"] == "issue_report"
        assert rows[0]["severity"] == "high"
        assert rows[0]["processed"] is False

    async def test_write_feedback_defaults(self):
        """Default severity and type when not specified."""
        scope = _scout_scope()
        tool = WriteFeedbackTool(scope=scope)
        tool.db = StatefulDBMock(scope)

        result = await tool.execute(raw_content="Something happened")

        rows = tool.db.tables["feedback_queue"]
        assert len(rows) == 1
        assert rows[0]["feedback_type"] == "unclassified"
        assert rows[0]["severity"] == "medium"
        assert "recorded" in result.lower()


# ---------------------------------------------------------------------------
# Layer 1 — SendMessageTool
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
class TestSendMessageTool:
    """Direct tool.execute() tests for SendMessageTool."""

    async def test_send_message_with_feishu_client(self):
        scope = _scout_scope()
        feishu_client = MagicMock()
        feishu_client.send_text = AsyncMock(return_value=None)

        tool = SendMessageTool(scope=scope, feishu_client=feishu_client)
        result = await tool.execute(text="Hello group!")

        feishu_client.send_text.assert_awaited_once_with("oc_github_001", "Hello group!", thread_id=None)
        assert "sent" in result.lower()

    async def test_send_message_without_client_stubs(self):
        """No Feishu client — should log and return stub message."""
        scope = _scout_scope()
        tool = SendMessageTool(scope=scope, feishu_client=None)

        result = await tool.execute(text="Hello group!")

        assert "no feishu client" in result.lower() or "logged" in result.lower()
        assert "Hello group!" in result

    async def test_send_message_no_group_id_returns_error(self):
        """Scope without group_id — should return error."""
        scope = AgentScope(project_id="test_proj", agent_id="scout:test_proj")
        tool = SendMessageTool(scope=scope, feishu_client=None)

        result = await tool.execute(text="oops")

        assert "error" in result.lower() or "no group_id" in result.lower()


# ---------------------------------------------------------------------------
# Layer 1 — RunSkillTool
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
class TestRunSkillTool:
    """Direct tool.execute() tests for RunSkillTool."""

    async def test_run_skill_executes_subprocess(self, tmp_path: Path):
        """Real skill stub script runs as subprocess via SkillPipeline."""
        scope = _scout_scope()
        project_root = tmp_path / "test_proj"
        project_root.mkdir(parents=True)

        # Install a skill stub that echoes input
        install_skill_stub(project_root, "issue-triager")

        tool = RunSkillTool(
            scope=scope,
            workspace=tmp_path,
            installed_skills=[{
                "name": "issue-triager",
                "version": "1.0.0",
                "source": "project-local",
            }],
        )

        result = await tool.execute(
            skill_name="issue-triager",
            input_data={"message": "test input", "context": {}},
        )

        # The default stub echoes input back
        assert "test input" in result or "result" in result

    async def test_run_skill_timeout_raises_skill_error(self, tmp_path: Path):
        """Skill script that sleeps longer than timeout should fail."""
        scope = _scout_scope()
        project_root = tmp_path / "test_proj"
        project_root.mkdir(parents=True)

        # Create a slow skill
        skill_dir = project_root / "skills" / "promoted" / "slow-skill"
        (skill_dir / "scripts").mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text(
            "---\nname: slow-skill\nversion: 1.0.0\nskill_type: handler\ntimeout_seconds: 1\n---\n",
            encoding="utf-8",
        )
        (skill_dir / "scripts" / "run.py").write_text(
            "import time, json, sys\ndata = json.load(sys.stdin)\ntime.sleep(10)\n"
            'json.dump({"result": {}, "error": None}, sys.stdout)\n',
            encoding="utf-8",
        )

        from hive.skills.pipeline import SkillPipeline
        from hive.skills.registry import SkillRegistry

        pipeline = SkillPipeline(
            registry=SkillRegistry.for_project(project_root),
            timeout=1,
        )
        tool = RunSkillTool(
            scope=scope,
            pipeline=pipeline,
            workspace=tmp_path,
            installed_skills=[{
                "name": "slow-skill",
                "version": "1.0.0",
                "source": "project-local",
            }],
        )

        # Should timeout and raise, or return an error
        try:
            result = await tool.execute(
                skill_name="slow-skill",
                input_data={"message": "trigger timeout"},
            )
            # Some implementations return error as string
            assert "timeout" in result.lower() or "error" in result.lower()
        except Exception as exc:
            assert "timeout" in str(exc).lower() or "timed out" in str(exc).lower()

    async def test_run_skill_refuses_uninstalled_skill(self, tmp_path: Path):
        scope = _scout_scope()
        project_root = tmp_path / "test_proj"
        project_root.mkdir(parents=True)
        install_skill_stub(project_root, "issue-triager")

        tool = RunSkillTool(scope=scope, workspace=tmp_path, installed_skills=[])

        result = await tool.execute(
            skill_name="issue-triager",
            input_data={"message": "test input", "context": {}},
        )

        assert "Policy denied" in result
        assert "not installed" in result


# ---------------------------------------------------------------------------
# Layer 2 — Agent integration: Scout issue triage end-to-end
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
class TestScoutIssueTriageIntegration:
    """Scout.run() triggers run_skill → write_feedback → send_message
    with real tool dispatch."""

    async def test_scout_issue_triage_end_to_end(self, agent_factory, tmp_path: Path):
        """Full LLM → tool → side-effect chain for Scout issue triage."""
        project_id = "test_proj"
        group_id = "oc_github_001"

        # Setup project with skill stub
        proj_dir = tmp_path / "projects" / project_id
        proj_dir.mkdir(parents=True, exist_ok=True)
        (proj_dir / "skills" / "promoted").mkdir(parents=True, exist_ok=True)
        install_skill_stub(proj_dir, "issue-triager")

        # LLM script: run_skill → write_feedback → send_message → done
        script = [
            tool_response(("run_skill", {
                "skill_name": "issue-triager",
                "input_data": {
                    "message": "skill install fails",
                    "context": {"title": "Issue #342"},
                },
            })),
            tool_response(("write_feedback", {
                "raw_content": "Issue #342: skill install FileNotFoundError",
                "feedback_type": "issue_report",
                "severity": "high",
            })),
            tool_response(("send_message", {
                "text": "Issue #342 triaged as P1 bug.",
            })),
            text_response("Issue #342 has been triaged."),
        ]

        agent, provider = agent_factory(
            role="scout",
            project_id=project_id,
            group_id=group_id,
            tools=["run_skill", "write_feedback", "send_message"],
            installed_skills=[{
                "name": "issue-triager",
                "version": "1.0.0",
                "source": "project-local",
            }],
            llm_script=script,
        )

        # Wire workspace into tools
        for tool_obj in agent.tools._tools.values():
            if hasattr(tool_obj, "_workspace"):
                tool_obj._workspace = tmp_path / "projects"

        result = await agent.run(
            "[Issue #342] skill install fails",
            sender="github-user-abc",
        )

        assert result
        assert len(provider.call_log) == 4

    async def test_sender_prepended_to_user_message(self, agent_factory):
        """Agent runtime should prepend sender name to the user message."""
        agent, provider = agent_factory(
            role="scout",
            group_id="oc_github_001",
            tools=[],
            llm_script=[text_response("ok")],
        )

        await agent.run("hello", sender="Alice")

        first_call = provider.call_log[0]
        user_msgs = [m for m in first_call["messages"] if m["role"] == "user"]
        assert any("Alice" in m["content"] for m in user_msgs)
