"""Tests for the list_assigned_skills helper tool."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import yaml

from hive.agent.scope import AgentScope
from hive.agent.tools.system_tools import ListAssignedSkillsTool


def _write_skill(
    root: Path,
    *,
    skill_name: str,
    version: str,
    description: str,
    capabilities: list[str] | None = None,
) -> None:
    skill_dir = root / skill_name
    (skill_dir / "scripts").mkdir(parents=True, exist_ok=True)
    capabilities_block = ""
    if capabilities:
        capabilities_block = "capabilities:\n" + "".join(f"  - {capability}\n" for capability in capabilities)
    (skill_dir / "SKILL.md").write_text(
        (
            f"---\nname: {skill_name}\nversion: {version}\ndescription: {description}\n"
            f"skill_type: handler\n{capabilities_block}---\n"
        ),
        encoding="utf-8",
    )
    (skill_dir / "scripts" / "run.py").write_text("print('ok')\n", encoding="utf-8")


def test_list_assigned_skills_keeper_reads_keeper_and_scout_assignments(tmp_path: Path) -> None:
    workspace = tmp_path / "projects"
    project_root = workspace / "proj_skills"
    group_root = project_root / "groups" / "oc_group_001"
    group_root.mkdir(parents=True)
    builtin_root = tmp_path / "skills"

    _write_skill(
        builtin_root,
        skill_name="intent-classifier-hybrid",
        version="1.0.0",
        description="Intent routing skill",
        capabilities=["routing.intent.classify"],
    )
    _write_skill(
        builtin_root,
        skill_name="document-reader-pdf",
        version="1.0.0",
        description="Read local PDF files",
        capabilities=["document.read.pdf"],
    )

    (project_root / "config.yaml").write_text(
        yaml.safe_dump(
            {
                "project": {"id": "proj_skills"},
                "keeper": {"installed_skills": [{"name": "document-reader-pdf", "version": "1.0.0"}]},
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    (group_root / "config.yaml").write_text(
        yaml.safe_dump(
            {
                "group": {"id": "oc_group_001", "name": "Xiaomi Auto Scout", "type": "internal"},
                "installed_skills": [{"name": "intent-classifier-hybrid", "version": "1.0.0"}],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    tool = ListAssignedSkillsTool(
        scope=AgentScope(project_id="proj_skills", agent_id="keeper:proj_skills"),
        workspace=workspace,
    )

    payload = json.loads(asyncio.run(tool.execute()))

    assert payload["viewer_role"] == "keeper"
    assert payload["keeper"]["installed_skills"][0]["name"] == "document-reader-pdf"
    assert payload["keeper"]["installed_skills"][0]["description"] == "Read local PDF files"
    assert payload["scouts"][0]["group_name"] == "Xiaomi Auto Scout"
    assert payload["scouts"][0]["installed_skills"][0]["name"] == "intent-classifier-hybrid"
    assert payload["scouts"][0]["installed_skills"][0]["capabilities"] == ["routing.intent.classify"]


def test_list_assigned_skills_scout_returns_current_agent_only(tmp_path: Path) -> None:
    workspace = tmp_path / "projects"
    project_root = workspace / "proj_skills"
    group_root = project_root / "groups" / "oc_group_002"
    group_root.mkdir(parents=True)
    builtin_root = tmp_path / "skills"

    _write_skill(
        builtin_root,
        skill_name="feedback-detector-sentiment",
        version="1.0.0",
        description="Detect sentiment from feedback",
        capabilities=["feedback.sentiment.detect"],
    )

    (group_root / "config.yaml").write_text(
        yaml.safe_dump(
            {
                "group": {"id": "oc_group_002", "name": "Sentiment Room", "type": "internal"},
                "installed_skills": [{"name": "feedback-detector-sentiment", "version": "1.0.0"}],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    tool = ListAssignedSkillsTool(
        scope=AgentScope(
            project_id="proj_skills",
            group_id="oc_group_002",
            agent_id="scout:proj_skills:oc_group_002",
        ),
        workspace=workspace,
    )

    payload = json.loads(asyncio.run(tool.execute()))

    assert payload["viewer_role"] == "scout"
    assert payload["current_agent"]["group_name"] == "Sentiment Room"
    assert payload["current_agent"]["installed_skills"][0]["name"] == "feedback-detector-sentiment"
    assert payload["summary"]["skill_count"] == 1
