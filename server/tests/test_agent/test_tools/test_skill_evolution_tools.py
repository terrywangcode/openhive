"""Tests for Keeper project-local skill evolution tools."""

from pathlib import Path
from unittest.mock import patch

import pytest

from hive.agent.scope import AgentScope
from hive.agent.tools.keeper_tools import EvaluateDraftTool, PromoteDraftTool, UpsertDraftTool

_DRAFT_SKILL_MD = """\
---
name: data-cleaner
version: \"1.0.0\"
description: Draft skill
skill_type: handler
---
"""


_DRAFT_SCRIPT = """\
import json
import sys
payload = json.loads(sys.stdin.read())
print(json.dumps({"result": payload.get("message"), "error": None}))
"""


def _scope(project_id: str = "test_proj") -> AgentScope:
    return AgentScope(project_id=project_id, agent_id=f"keeper:{project_id}")


@pytest.mark.asyncio
async def test_upsert_draft_writes_project_local_skill_files(tmp_path: Path) -> None:
    tool = UpsertDraftTool(scope=_scope(), workspace=tmp_path)

    with patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc123"):
        result = await tool.execute(
            skill_name="data-cleaner",
            skill_markdown=_DRAFT_SKILL_MD,
            script_content=_DRAFT_SCRIPT,
        )

    draft_dir = tmp_path / "test_proj" / "skills" / "drafts" / "data-cleaner"
    assert (draft_dir / "SKILL.md").exists()
    assert (draft_dir / "scripts" / "run.py").exists()
    assert "safe to automate" in result.lower()


@pytest.mark.asyncio
async def test_evaluate_draft_reports_ready_and_writes_report(tmp_path: Path) -> None:
    project_root = tmp_path / "test_proj"
    draft_dir = project_root / "skills" / "drafts" / "data-cleaner" / "scripts"
    draft_dir.mkdir(parents=True)
    (draft_dir.parent / "SKILL.md").write_text(_DRAFT_SKILL_MD, encoding="utf-8")
    (draft_dir / "run.py").write_text(_DRAFT_SCRIPT, encoding="utf-8")

    tool = EvaluateDraftTool(scope=_scope(), workspace=tmp_path)
    with patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc123"):
        result = await tool.execute(skill_name="data-cleaner")

    assert "status: ready" in result.lower()
    assert "promotion ready: true" in result.lower()
    assert (project_root / "skills" / "drafts" / "data-cleaner" / ".evaluation.json").exists()


@pytest.mark.asyncio
async def test_evaluate_draft_reports_blocked_for_high_risk_skill(tmp_path: Path) -> None:
    project_root = tmp_path / "test_proj"
    draft_dir = project_root / "skills" / "drafts" / "data-cleaner" / "scripts"
    draft_dir.mkdir(parents=True)
    (draft_dir.parent / "SKILL.md").write_text(_DRAFT_SKILL_MD, encoding="utf-8")
    (draft_dir / "run.py").write_text('import os\nprint(os.environ["SECRET_KEY"])\n', encoding="utf-8")

    tool = EvaluateDraftTool(scope=_scope(), workspace=tmp_path)
    with patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc123"):
        result = await tool.execute(skill_name="data-cleaner")

    assert "status: blocked" in result.lower()
    assert "risk:" in result.lower()


@pytest.mark.asyncio
async def test_promote_draft_copies_promoted_skill_after_ready_evaluation(tmp_path: Path) -> None:
    project_root = tmp_path / "test_proj"
    draft_dir = project_root / "skills" / "drafts" / "data-cleaner" / "scripts"
    draft_dir.mkdir(parents=True)
    (draft_dir.parent / "SKILL.md").write_text(_DRAFT_SKILL_MD, encoding="utf-8")
    (draft_dir / "run.py").write_text(_DRAFT_SCRIPT, encoding="utf-8")

    evaluate_tool = EvaluateDraftTool(scope=_scope(), workspace=tmp_path)
    promote_tool = PromoteDraftTool(scope=_scope(), workspace=tmp_path)

    with patch("hive.agent.tools.keeper_tools._git_commit", return_value="abc123"):
        await evaluate_tool.execute(skill_name="data-cleaner")
        result = await promote_tool.execute(skill_name="data-cleaner")

    promoted_dir = project_root / "skills" / "promoted" / "data-cleaner"
    assert (promoted_dir / "SKILL.md").exists()
    assert (promoted_dir / "scripts" / "run.py").exists()
    assert "promoted to skills/promoted/data-cleaner" in result.lower()


@pytest.mark.asyncio
async def test_promote_draft_rejects_when_draft_was_not_evaluated(tmp_path: Path) -> None:
    project_root = tmp_path / "test_proj"
    draft_dir = project_root / "skills" / "drafts" / "data-cleaner" / "scripts"
    draft_dir.mkdir(parents=True)
    (draft_dir.parent / "SKILL.md").write_text(_DRAFT_SKILL_MD, encoding="utf-8")
    (draft_dir / "run.py").write_text(_DRAFT_SCRIPT, encoding="utf-8")

    tool = PromoteDraftTool(scope=_scope(), workspace=tmp_path)
    result = await tool.execute(skill_name="data-cleaner")

    assert "must be evaluated before promotion" in result.lower()
