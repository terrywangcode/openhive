"""Tests for governed project-local skill evolution."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hive.skills.evolution import (
    ProjectSkillDraftNotFoundError,
    ProjectSkillEvolutionService,
    ProjectSkillPromotionConflictError,
)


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
