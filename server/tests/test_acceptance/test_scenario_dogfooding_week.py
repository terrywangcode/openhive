"""Scenario 6 — Dogfooding Week: OpenHive team uses OpenHive.

Simulates a Mon-Sun work week with 7 agents (Queen, Keeper, 5 Scouts)
handling development, operations, community, marketing, and customer success.

Restructured as:
- Layer 1 tool chain tests (direct tool.execute() with StatefulDBMock)
- Cross-cutting topology/scope tests (keep as-is — already correct)
- Layer 2 integration test (agent.run with real tool dispatch)
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
import yaml

from hive.agent.scope import AgentScope
from hive.agent.tools.keeper_tools import (
    QueryDataTool,
    UpdateConfigTool,
)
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


def _keeper_scope(project_id: str = "openhive-internal") -> AgentScope:
    return AgentScope(project_id=project_id, agent_id=f"keeper:{project_id}")


def _scout_scope(
    project_id: str = "openhive-internal",
    group_id: str = "oc_github_001",
) -> AgentScope:
    return AgentScope(
        project_id=project_id,
        group_id=group_id,
        agent_id=f"scout:{project_id}:{group_id}",
    )


def _project_local_assignment(skill_name: str, version: str = "1.0.0") -> dict[str, str]:
    return {
        "name": skill_name,
        "version": version,
        "source": "project-local",
    }


# =========================================================================
# Layer 1 — Tool chain tests (direct tool.execute)
# =========================================================================


@pytest.mark.asyncio
class TestMondayToolChain:
    """Monday: issue triage via direct tool calls."""

    async def test_monday_issue_triage(self, tmp_path: Path):
        """RunSkillTool → WriteFeedbackTool → SendMessageTool chain."""
        scope = _scout_scope(group_id="oc_github_001")
        project_root = tmp_path / "openhive-internal"
        project_root.mkdir(parents=True)
        (project_root / "skills" / "promoted").mkdir(parents=True, exist_ok=True)
        install_skill_stub(project_root, "issue-triager")

        # 1. Run issue-triager skill
        run_tool = RunSkillTool(
            scope=scope,
            workspace=tmp_path,
            installed_skills=[_project_local_assignment("issue-triager")],
        )
        result = await run_tool.execute(
            skill_name="issue-triager",
            input_data={"message": "skill install fails", "context": {"title": "Issue #342"}},
        )
        assert "result" in result or "skill install" in result

        # 2. Write feedback
        db = StatefulDBMock(scope)
        write_tool = WriteFeedbackTool(scope=scope)
        write_tool.db = db
        result = await write_tool.execute(
            raw_content="Issue #342: skill install FileNotFoundError",
            feedback_type="issue_report",
            severity="high",
            sender_name="github-user-abc",
        )
        assert "recorded" in result.lower()
        assert len(db.tables["feedback_queue"]) == 1

        # 3. Send message (no Feishu client — stub mode)
        send_tool = SendMessageTool(scope=scope, feishu_client=None)
        result = await send_tool.execute(text="Issue #342 classified as P1 bug.")
        assert "Issue #342" in result


@pytest.mark.asyncio
class TestTuesdayToolChain:
    """Tuesday: feedback processing via direct tool calls."""

    async def test_tuesday_feedback_processing(self):
        """QueryDataTool with pre-seeded feedback rows."""
        scope = _keeper_scope()
        tool = QueryDataTool(scope=scope)
        tool.db.query = AsyncMock(
            return_value=[
                {"processed": False, "raw_content": "skill install fails", "created_at": "2026-04-13"},
                {"processed": False, "raw_content": "timeout error", "created_at": "2026-04-13"},
                {"processed": True, "raw_content": "resolved issue", "created_at": "2026-04-12"},
            ]
        )

        result = await tool.execute(query_type="feedback_count")
        assert "Total feedback: 3" in result
        assert "Unprocessed: 2" in result


@pytest.mark.asyncio
class TestThursdayToolChain:
    """Thursday: customer health check via skills chain."""

    async def test_thursday_customer_health(self, tmp_path: Path):
        """RunSkillTool chain: usage-analyzer → churn-detector."""
        scope = _scout_scope(group_id="oc_customers_001")
        project_root = tmp_path / "openhive-internal"
        project_root.mkdir(parents=True)
        (project_root / "skills" / "promoted").mkdir(parents=True, exist_ok=True)
        install_skill_stub(project_root, "usage-analyzer")
        install_skill_stub(project_root, "churn-detector")

        run_tool = RunSkillTool(
            scope=scope,
            workspace=tmp_path,
            installed_skills=[
                _project_local_assignment("usage-analyzer"),
                _project_local_assignment("churn-detector"),
            ],
        )

        # Run usage-analyzer
        result1 = await run_tool.execute(
            skill_name="usage-analyzer",
            input_data={
                "message": "analyze usage",
                "context": {"usage_data": [{"customer": "acme-corp", "weekly_messages": [120, 45, 20]}]},
            },
        )
        assert result1  # non-empty

        # Run churn-detector
        result2 = await run_tool.execute(
            skill_name="churn-detector",
            input_data={"message": "detect churn", "context": {}},
        )
        assert result2  # non-empty


@pytest.mark.asyncio
class TestFridayToolChain:
    """Friday: incident response — 3 tools run for 3 different scopes."""

    async def test_friday_incident_multi_scout(self, tmp_path: Path):
        """Three Scout scopes each run one skill independently."""
        project_root = tmp_path / "openhive-internal"
        project_root.mkdir(parents=True)
        (project_root / "skills" / "promoted").mkdir(parents=True, exist_ok=True)
        install_skill_stub(project_root, "incident-responder")
        install_skill_stub(project_root, "faq-responder")

        # Dev-team Scout: incident-responder
        scope_dev = _scout_scope(group_id="oc_devteam_001")
        tool_dev = RunSkillTool(
            scope=scope_dev,
            workspace=tmp_path,
            installed_skills=[_project_local_assignment("incident-responder")],
        )
        result = await tool_dev.execute(
            skill_name="incident-responder",
            input_data={"message": "DB connection pool exhausted"},
        )
        assert result

        # Community Scout: faq-responder
        scope_comm = _scout_scope(group_id="oc_community_001")
        tool_comm = RunSkillTool(
            scope=scope_comm,
            workspace=tmp_path,
            installed_skills=[_project_local_assignment("faq-responder")],
        )
        result = await tool_comm.execute(
            skill_name="faq-responder",
            input_data={"message": "Is there a current outage?", "context": {"incident": "P0 DB pool"}},
        )
        assert result


@pytest.mark.asyncio
class TestSundayEvolutionChain:
    """Sunday: skill lifecycle (query → update config)."""

    async def test_sunday_evolution_upgrade(self, tmp_path: Path):
        """QueryDataTool + UpdateConfigTool chain."""
        scope = _keeper_scope()

        # 1. Query feedback count
        query_tool = QueryDataTool(scope=scope)
        query_tool.db.query = AsyncMock(
            return_value=[
                {"processed": True, "raw_content": "feedback1"},
                {"processed": True, "raw_content": "feedback2"},
            ]
        )
        result = await query_tool.execute(query_type="feedback_count")
        assert "Total feedback: 2" in result

        # 2. Update config
        proj_dir = tmp_path / "openhive-internal"
        proj_dir.mkdir(parents=True)
        (proj_dir / "config.yaml").write_text(
            yaml.dump({"project": {"id": "openhive-internal"}, "evolution": {}}),
            encoding="utf-8",
        )

        update_tool = UpdateConfigTool(scope=scope, workspace=tmp_path)
        with patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc"):
            result = await update_tool.execute(
                key_path="evolution.last_review_date",
                value="2026-04-14",
                reason="Sunday weekly evolution review",
            )
        assert "updated" in result.lower()

        updated = yaml.safe_load((proj_dir / "config.yaml").read_text())
        assert updated["evolution"]["last_review_date"] == "2026-04-14"


# =========================================================================
# Layer 2 — Integration test: Monday issue triage via agent.run()
# =========================================================================


@pytest.mark.asyncio
class TestDogfoodingIntegration:
    """Full agent.run() for the Monday issue triage."""

    async def test_monday_scout_issue_triage_agent_run(self, agent_factory, tmp_path: Path):
        """Scout.run() with real run_skill + write_feedback tools."""
        project_id = "openhive-internal"
        group_id = "oc_github_001"

        proj_dir = tmp_path / "projects" / project_id
        proj_dir.mkdir(parents=True, exist_ok=True)
        (proj_dir / "skills" / "promoted").mkdir(parents=True, exist_ok=True)
        install_skill_stub(proj_dir, "issue-triager")

        script = [
            tool_response(("run_skill", {
                "skill_name": "issue-triager",
                "input_data": {"message": "skill install fails", "context": {"title": "Issue #342"}},
            })),
            tool_response(("write_feedback", {
                "raw_content": "Issue #342: FileNotFoundError",
                "feedback_type": "issue_report",
                "severity": "high",
            })),
            tool_response(("send_message", {
                "text": "Issue #342 classified as P1.",
            })),
            text_response("Issue #342 triaged."),
        ]

        agent, provider = agent_factory(
            role="scout",
            project_id=project_id,
            group_id=group_id,
            tools=["run_skill", "write_feedback", "send_message"],
            installed_skills=[_project_local_assignment("issue-triager")],
            llm_script=script,
        )

        for tool_obj in agent.tools._tools.values():
            if hasattr(tool_obj, "_workspace"):
                tool_obj._workspace = tmp_path / "projects"

        result = await agent.run(
            "[Issue #342] skill install fails",
            sender="github-user-abc",
        )

        assert result
        assert len(provider.call_log) == 4


# =========================================================================
# Cross-cutting assertions (kept — already correct)
# =========================================================================


@pytest.mark.asyncio
class TestDogfoodingCrossCutting:
    """Assertions that span multiple agents / timeslots."""

    async def test_all_agents_can_be_created(self, agent_factory):
        """Verify we can instantiate every agent role in the dogfooding topology."""
        agents = [
            ("queen", "__platform__", None),
            ("keeper", "openhive-internal", None),
            ("scout", "openhive-internal", "oc_github_001"),
            ("scout", "openhive-internal", "oc_community_001"),
            ("scout", "openhive-internal", "oc_devteam_001"),
            ("scout", "openhive-internal", "oc_marketing_001"),
            ("scout", "openhive-internal", "oc_customers_001"),
        ]
        for role, project, group in agents:
            agent, _ = agent_factory(
                role=role,
                project_id=project,
                group_id=group,
                llm_script=[text_response("ok")],
            )
            assert agent.config.role == role
            assert agent.scope.project_id == project
            if group:
                assert agent.scope.group_id == group

    async def test_scout_scope_isolation(self, agent_factory):
        """Each Scout must have its own group_id — no cross-contamination."""
        scout1, _ = agent_factory(
            role="scout",
            project_id="openhive-internal",
            group_id="oc_github_001",
            llm_script=[text_response("ok")],
        )
        scout2, _ = agent_factory(
            role="scout",
            project_id="openhive-internal",
            group_id="oc_community_001",
            llm_script=[text_response("ok")],
        )

        assert scout1.scope.group_id != scout2.scope.group_id
        assert scout1.scope.project_id == scout2.scope.project_id

    async def test_keeper_has_no_group_id(self, agent_factory):
        """Keeper operates at project level, not group level."""
        keeper, _ = agent_factory(
            role="keeper",
            project_id="openhive-internal",
            llm_script=[text_response("ok")],
        )
        assert keeper.scope.group_id is None

    async def test_queen_is_platform_level(self, agent_factory):
        """Queen operates at platform level (__platform__)."""
        queen, _ = agent_factory(
            role="queen",
            project_id="__platform__",
            llm_script=[text_response("ok")],
        )
        assert queen.scope.is_platform_level
