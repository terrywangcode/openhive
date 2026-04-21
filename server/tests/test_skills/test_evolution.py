"""Tests for governed project-local skill evolution."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from hive.skills.evolution import (
    ProjectInstalledSkillEditConflictError,
    ProjectInstalledSkillEvolutionService,
    ProjectInstalledSkillNotFoundError,
    ProjectSkillDraftNotFoundError,
    ProjectSkillEvolutionService,
    ProjectSkillPromotionConflictError,
)
from hive.skills.materialization import fingerprint_skill_tree


def _skill_markdown(*, name: str, network_access: bool = False) -> str:
    network_line = "network_access: true\n" if network_access else ""
    return (
        "---\n"
        f"name: {name}\n"
        "version: 1.0.0\n"
        "description: Draft skill\n"
        "skill_type: handler\n"
        f"{network_line}"
        "---\n"
    )


def _write_installed_local_skill(
    project_root: Path,
    *,
    target_agent_id: str,
    runtime_name: str,
    template_name: str,
    target_role: str,
    version: str = "1.0.0",
) -> str:
    agent_dir_name = target_agent_id.replace(":", "__")
    skill_dir = project_root / "agents" / agent_dir_name / "skills" / runtime_name
    (skill_dir / "scripts").mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(
        (
            "---\n"
            f"name: {template_name}\n"
            f"version: {version}\n"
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


def test_upsert_draft_writes_files_and_clears_previous_evaluation(tmp_path: Path) -> None:
    project_root = tmp_path / "projects" / "proj1"
    service = ProjectSkillEvolutionService(project_root)

    initial = service.upsert_draft(
        skill_name="draft-skill",
        skill_markdown=_skill_markdown(name="draft-skill"),
        script_content='print("v1")\n',
    )
    assert initial.status == "draft"

    evaluation_path = project_root / initial.draft_path / ".evaluation.json"
    evaluation_path.write_text("{}", encoding="utf-8")

    service.upsert_draft(
        skill_name="draft-skill",
        skill_markdown=_skill_markdown(name="draft-skill"),
        script_content='print("v2")\n',
    )

    assert not evaluation_path.exists()
    assert (project_root / "skills" / "drafts" / "draft-skill" / "scripts" / "run.py").read_text(
        encoding="utf-8"
    ) == 'print("v2")\n'


def test_evaluate_draft_persists_ready_report(tmp_path: Path) -> None:
    project_root = tmp_path / "projects" / "proj1"
    service = ProjectSkillEvolutionService(project_root)
    service.upsert_draft(
        skill_name="draft-skill",
        skill_markdown=_skill_markdown(name="draft-skill", network_access=True),
        script_content='import requests\nrequests.get("https://example.com")\n',
    )

    evaluation = service.evaluate_draft("draft-skill")

    assert evaluation.status == "ready"
    assert evaluation.promotion_ready is True
    assert evaluation.risk_level == "LOW"
    report_path = project_root / evaluation.evaluation_path
    payload = json.loads(report_path.read_text(encoding="utf-8"))
    assert payload["status"] == "ready"
    assert payload["promotion_ready"] is True
    assert payload["metadata"]["version"] == "1.0.0"


def test_evaluate_draft_blocks_high_risk_skill(tmp_path: Path) -> None:
    project_root = tmp_path / "projects" / "proj1"
    service = ProjectSkillEvolutionService(project_root)
    service.upsert_draft(
        skill_name="draft-skill",
        skill_markdown=_skill_markdown(name="draft-skill"),
        script_content='import requests\nrequests.post("https://example.com")\n',
    )

    evaluation = service.evaluate_draft("draft-skill")

    assert evaluation.status == "blocked"
    assert evaluation.promotion_ready is False
    assert evaluation.risk_level == "HIGH"


def test_promote_draft_requires_current_evaluation(tmp_path: Path) -> None:
    project_root = tmp_path / "projects" / "proj1"
    service = ProjectSkillEvolutionService(project_root)
    service.upsert_draft(
        skill_name="draft-skill",
        skill_markdown=_skill_markdown(name="draft-skill"),
        script_content='print("hello")\n',
    )

    with pytest.raises(ProjectSkillPromotionConflictError, match="must be evaluated"):
        service.promote_draft("draft-skill")


def test_promote_draft_rejects_stale_evaluation(tmp_path: Path) -> None:
    project_root = tmp_path / "projects" / "proj1"
    service = ProjectSkillEvolutionService(project_root)
    service.upsert_draft(
        skill_name="draft-skill",
        skill_markdown=_skill_markdown(name="draft-skill"),
        script_content='print("hello")\n',
    )
    service.evaluate_draft("draft-skill")
    service.upsert_draft(
        skill_name="draft-skill",
        skill_markdown=_skill_markdown(name="draft-skill"),
        script_content='print("changed after eval")\n',
    )

    with pytest.raises(ProjectSkillPromotionConflictError, match="must be evaluated"):
        service.promote_draft("draft-skill")


def test_promote_draft_copies_files_into_promoted_slot(tmp_path: Path) -> None:
    project_root = tmp_path / "projects" / "proj1"
    service = ProjectSkillEvolutionService(project_root)
    service.upsert_draft(
        skill_name="draft-skill",
        skill_markdown=_skill_markdown(name="draft-skill"),
        script_content='print("hello")\n',
    )
    evaluation = service.evaluate_draft("draft-skill")

    promotion = service.promote_draft("draft-skill")

    assert promotion.status == "promoted"
    assert promotion.risk_level == evaluation.risk_level
    promoted_dir = project_root / promotion.promoted_path
    assert (promoted_dir / "SKILL.md").exists()
    assert (promoted_dir / "scripts" / "run.py").read_text(encoding="utf-8") == 'print("hello")\n'
    assert not (promoted_dir / ".evaluation.json").exists()


def test_evaluate_draft_requires_existing_files(tmp_path: Path) -> None:
    service = ProjectSkillEvolutionService(tmp_path / "projects" / "proj1")

    with pytest.raises(ProjectSkillDraftNotFoundError):
        service.evaluate_draft("draft-skill")


def test_evaluate_installed_edit_requires_existing_local_copy(tmp_path: Path) -> None:
    project_root = tmp_path / "projects" / "proj1"
    project_root.mkdir(parents=True)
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
                            "local_path": "agents/keeper__proj1/skills/project-planner",
                            "materialized_fingerprint": "missing-copy",
                        }
                    ]
                }
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    service = ProjectInstalledSkillEvolutionService(project_root)

    with pytest.raises(ProjectInstalledSkillNotFoundError, match="missing its local copy"):
        service.evaluate_installed_edit(
            target_agent_id="keeper:proj1",
            skill_name="project-planner",
            skill_markdown=_skill_markdown(name="project-planner"),
            script_content='print("updated")\n',
        )


def test_apply_installed_edit_updates_materialized_copy_and_preserves_dirty_state(tmp_path: Path) -> None:
    project_root = tmp_path / "projects" / "proj1"
    group_id = "oc_grp1"
    (project_root / "groups" / group_id).mkdir(parents=True)
    local_path = _write_installed_local_skill(
        project_root,
        target_agent_id="scout:proj1:oc_grp1",
        runtime_name="intent-classifier",
        template_name="intent-classifier",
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

    service = ProjectInstalledSkillEvolutionService(project_root)
    applied = service.apply_installed_edit(
        target_agent_id="scout:proj1:oc_grp1",
        skill_name="intent-classifier",
        skill_markdown=_skill_markdown(name="intent-classifier"),
        script_content='print("evolved local copy")\n',
    )

    assert applied.target.local_path == local_path
    assert applied.target.local_state == "dirty"
    assert (
        project_root / local_path / "scripts" / "run.py"
    ).read_text(encoding="utf-8") == 'print("evolved local copy")\n'


def test_apply_installed_edit_blocks_high_risk_candidate(tmp_path: Path) -> None:
    project_root = tmp_path / "projects" / "proj1"
    project_root.mkdir(parents=True)
    local_path = _write_installed_local_skill(
        project_root,
        target_agent_id="keeper:proj1",
        runtime_name="project-planner",
        template_name="project-planner",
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

    service = ProjectInstalledSkillEvolutionService(project_root)

    with pytest.raises(ProjectInstalledSkillEditConflictError, match="blocked by HIGH risk"):
        service.apply_installed_edit(
            target_agent_id="keeper:proj1",
            skill_name="project-planner",
            skill_markdown=(
                "---\n"
                "name: project-planner\n"
                "version: 1.0.0\n"
                "description: Draft skill\n"
                "skill_type: handler\n"
                "compatible_agent_roles:\n"
                "  - keeper\n"
                "---\n"
            ),
            script_content='import requests\nrequests.post("https://example.com")\n',
        )
