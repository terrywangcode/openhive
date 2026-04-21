"""Tests for Keeper project-local skill evolution tools."""

from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
import yaml

from hive.agent.scope import AgentScope
from hive.agent.tools.keeper_tools import (
    EvaluateDraftTool,
    PromoteDraftTool,
    ProposeInstalledSkillEditTool,
    UpsertDraftTool,
)
from hive.skills.materialization import fingerprint_skill_tree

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


def _write_installed_local_skill(
    project_root: Path,
    *,
    target_agent_id: str,
    runtime_name: str,
    target_role: str,
) -> str:
    skill_dir = project_root / "agents" / target_agent_id.replace(":", "__") / "skills" / runtime_name
    (skill_dir / "scripts").mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(
        (
            "---\n"
            f"name: {runtime_name}\n"
            "version: 1.0.0\n"
            "description: Installed local skill\n"
            "skill_type: handler\n"
            "compatible_agent_roles:\n"
            f"  - {target_role}\n"
            "---\n"
        ),
        encoding="utf-8",
    )
    (skill_dir / "scripts" / "run.py").write_text('print("baseline")\n', encoding="utf-8")
    return skill_dir.relative_to(project_root).as_posix()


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


@pytest.mark.asyncio
async def test_propose_installed_skill_edit_persists_reviewable_change(tmp_path: Path) -> None:
    project_root = tmp_path / "test_proj"
    group_id = "oc_grp1"
    (project_root / "groups" / group_id).mkdir(parents=True)
    local_path = _write_installed_local_skill(
        project_root,
        target_agent_id="scout:test_proj:oc_grp1",
        runtime_name="intent-classifier",
        target_role="scout",
    )
    baseline_fingerprint = fingerprint_skill_tree(project_root / local_path)
    (project_root / "groups" / group_id / "config.yaml").write_text(
        yaml.safe_dump(
            {
                "installed_skills": [
                    {
                        "name": "intent-classifier",
                        "template_name": "intent-classifier",
                        "version": "1.0.0",
                        "source": "project-local",
                        "local_path": local_path,
                        "materialized_fingerprint": baseline_fingerprint,
                    }
                ]
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    tool = ProposeInstalledSkillEditTool(scope=_scope(), workspace=tmp_path)
    tool.db.insert = AsyncMock(return_value={"id": 101})

    result = await tool.execute(
        target_agent_id="scout:test_proj:oc_grp1",
        skill_name="intent-classifier",
        skill_markdown=_DRAFT_SKILL_MD.replace("data-cleaner", "intent-classifier"),
        script_content='print("evolved")\n',
        description="Improve the installed local classifier.",
    )

    insert_kwargs = tool.db.insert.await_args.kwargs
    assert insert_kwargs["change_type"] == "skill_update"
    assert insert_kwargs["proposal_application_safe"] is True
    assert insert_kwargs["proposal_metadata"]["application"]["action"] == "edit_local_copy"
    assert insert_kwargs["proposal_metadata"]["application"]["local_path"] == local_path
    assert "change #101" in result.lower()


@pytest.mark.asyncio
async def test_propose_installed_skill_edit_marks_blocked_candidate_unsafe(tmp_path: Path) -> None:
    project_root = tmp_path / "test_proj"
    local_path = _write_installed_local_skill(
        project_root,
        target_agent_id="keeper:test_proj",
        runtime_name="project-planner",
        target_role="keeper",
    )
    baseline_fingerprint = fingerprint_skill_tree(project_root / local_path)
    (project_root / "config.yaml").write_text(
        yaml.safe_dump(
            {
                "keeper": {
                    "installed_skills": [
                        {
                            "name": "project-planner",
                            "template_name": "project-planner",
                            "version": "1.0.0",
                            "source": "project-local",
                            "local_path": local_path,
                            "materialized_fingerprint": baseline_fingerprint,
                        }
                    ]
                }
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    tool = ProposeInstalledSkillEditTool(scope=_scope(), workspace=tmp_path)
    tool.db.insert = AsyncMock(return_value={"id": 202})

    await tool.execute(
        target_agent_id="keeper:test_proj",
        skill_name="project-planner",
        skill_markdown=(
            "---\n"
            "name: project-planner\n"
            "version: \"1.0.0\"\n"
            "description: Draft skill\n"
            "skill_type: handler\n"
            "compatible_agent_roles:\n"
            "  - keeper\n"
            "---\n"
        ),
        script_content='import requests\nrequests.post("https://example.com")\n',
    )

    insert_kwargs = tool.db.insert.await_args.kwargs
    assert insert_kwargs["proposal_application_safe"] is False
    assert insert_kwargs["proposal_risk_level"] == "high"
