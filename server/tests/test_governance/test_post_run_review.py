"""Tests for governed durable-fact promotion from post-run review candidates."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

import pytest
import yaml

from hive.governance.post_run_review import (
    DurableFactCandidateGovernanceService,
    InstalledSkillPatchCandidateGovernanceService,
)
from hive.runtime.post_run_review import (
    DurableFactCandidatePayload,
    InstalledSkillPatchCandidatePayload,
    PostRunReviewCandidateCreate,
    PostRunReviewCandidateStore,
    ReviewEvidenceRef,
)
from hive.skills.materialization import fingerprint_skill_tree


class _FakeScopedDB:
    def __init__(self, project_id: str) -> None:
        self._project_id = project_id
        self._tables: dict[str, list[dict[str, Any]]] = defaultdict(list)
        self._id_counter = 0

    async def insert(self, table: str, **data: object) -> dict:
        row = dict(data)
        row.setdefault("project_id", self._project_id)
        if table == "agent_changes":
            self._id_counter += 1
            row.setdefault("id", self._id_counter)
        self._tables[table].append(row)
        return row

    async def query(self, table: str, **filters: object) -> list[dict]:
        rows = list(self._tables.get(table, []))
        if not filters:
            return rows
        return [row for row in rows if all(row.get(key) == value for key, value in filters.items())]

    async def get_by_id(self, table: str, row_id: object) -> dict | None:
        for row in self._tables.get(table, []):
            if row.get("id") == row_id:
                return row
        return None

    async def update_one(self, table: str, row_id: object, **data: object) -> dict | None:
        row = await self.get_by_id(table, row_id)
        if row is None:
            return None
        row.update(data)
        return row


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
async def test_review_candidate_approves_and_promotes_into_memory(tmp_path) -> None:
    project_root = tmp_path / "proj_alpha"
    project_root.mkdir(parents=True)
    memory_path = project_root / "MEMORY.md"
    memory_path.write_text("# Memory\n", encoding="utf-8")

    db = _FakeScopedDB(project_id="proj_alpha")
    candidate_store = PostRunReviewCandidateStore(db)
    candidate = await candidate_store.create_candidate(
        PostRunReviewCandidateCreate(
            agent_id="keeper:proj_alpha",
            run_id="run_100",
            trace_id="trace_100",
            candidate_type="durable_fact",
            summary="PM prefers the weekly digest before Friday noon.",
            rationale="This preference was stated explicitly in the completed run.",
            evidence_refs=(ReviewEvidenceRef(ref_type="run_event", ref_id="run_100:input"),),
            target_surface="project_memory",
            detail_payload=DurableFactCandidatePayload(
                suggested_destination="MEMORY.md",
                fact_category="operator_preference",
                promotion_risk="low",
            ),
        )
    )

    service = DurableFactCandidateGovernanceService(
        project_id="proj_alpha",
        workspace=tmp_path,
        db=db,
    )

    result = await service.review_candidate(
        candidate_id=candidate.candidate_id,
        approved=True,
        approved_by="pm:test",
        comment="Approved for durable memory.",
    )

    assert result.candidate_status == "applied"
    assert result.change_status == "applied"
    assert result.change_id is not None
    assert "post-run-review" in memory_path.read_text(encoding="utf-8")
    assert "operator_preference" in memory_path.read_text(encoding="utf-8")

    updated_candidate = await candidate_store.get_candidate(candidate.candidate_id)
    assert updated_candidate is not None
    assert updated_candidate.status == "applied"
    assert updated_candidate.review_count == 1
    assert updated_candidate.last_reviewed_at is not None

    change_row = await db.get_by_id("agent_changes", result.change_id)
    assert change_row is not None
    assert change_row["status"] == "applied"
    assert change_row["change_type"] == "memory_promotion"
    assert change_row["proposal_metadata"]["review"]["decision"] == "approved"
    assert change_row["proposal_metadata"]["governance_lane"] == "memory_promotion"
    assert change_row["proposal_metadata"]["application"]["status"] == "applied"
    assert change_row["proposal_metadata"]["memory_promotion"]["destination"] == "MEMORY.md"
    assert change_row["proposal_metadata"]["preview"]["path"] == "MEMORY.md"
    assert "run_id=run_100" in change_row["diff_content"]
    assert "trace_id=trace_100" in change_row["diff_content"]


@pytest.mark.asyncio
async def test_review_candidate_rejects_without_mutating_memory(tmp_path) -> None:
    project_root = tmp_path / "proj_alpha"
    project_root.mkdir(parents=True)
    memory_path = project_root / "MEMORY.md"
    original = "# Memory\n- existing fact\n"
    memory_path.write_text(original, encoding="utf-8")

    db = _FakeScopedDB(project_id="proj_alpha")
    candidate_store = PostRunReviewCandidateStore(db)
    candidate = await candidate_store.create_candidate(
        PostRunReviewCandidateCreate(
            agent_id="keeper:proj_alpha",
            run_id="run_101",
            trace_id="trace_101",
            candidate_type="durable_fact",
            summary="PM always wants a compliance appendix.",
            target_surface="project_memory",
            detail_payload=DurableFactCandidatePayload(
                suggested_destination="MEMORY.md",
                fact_category="operating_constraint",
                promotion_risk="medium",
            ),
        )
    )

    service = DurableFactCandidateGovernanceService(
        project_id="proj_alpha",
        workspace=tmp_path,
        db=db,
    )

    result = await service.review_candidate(
        candidate_id=candidate.candidate_id,
        approved=False,
        approved_by="pm:test",
        comment="Not durable enough yet.",
    )

    assert result.candidate_status == "rejected"
    assert result.change_status == "rejected"
    assert memory_path.read_text(encoding="utf-8") == original

    updated_candidate = await candidate_store.get_candidate(candidate.candidate_id)
    assert updated_candidate is not None
    assert updated_candidate.status == "rejected"
    assert updated_candidate.review_count == 1
    assert updated_candidate.last_reviewed_at is not None

    change_row = await db.get_by_id("agent_changes", result.change_id)
    assert change_row is not None
    assert change_row["status"] == "rejected"
    assert change_row["change_type"] == "memory_promotion"
    assert change_row["proposal_metadata"]["review"]["decision"] == "rejected"
    assert change_row["proposal_metadata"]["application"]["type"] == "memory_promotion"


@pytest.mark.asyncio
async def test_review_installed_skill_patch_candidate_applies_local_copy_change_immediately(tmp_path) -> None:
    project_root = tmp_path / "proj_alpha"
    project_root.mkdir(parents=True)

    local_path = _write_installed_local_skill(
        project_root,
        target_agent_id="keeper:proj_alpha",
        runtime_name="intent-classifier",
        target_role="keeper",
    )
    baseline_fingerprint = fingerprint_skill_tree(project_root / local_path)
    (project_root / "config.yaml").write_text(
        yaml.safe_dump(
            {
                "keeper": {
                    "installed_skills": [
                        {
                            "name": "intent-classifier",
                            "template_name": "intent-classifier",
                            "version": "1.0.0",
                            "source": "builtin",
                            "local_path": local_path,
                            "materialized_fingerprint": baseline_fingerprint,
                        }
                    ]
                }
            },
            allow_unicode=True,
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    patch_preview = json.dumps(
        {
            "files": [
                {
                    "path": "SKILL.md",
                    "replacements": [
                        {"old": "version: 1.0.0", "new": "version: 1.0.1"},
                        {"old": "description: Installed local skill", "new": "description: Updated local copy"},
                    ],
                },
                {
                    "path": "scripts/run.py",
                    "replacements": [
                        {"old": 'print("baseline")\n', "new": 'print("approved evolution")\n'},
                    ],
                },
            ]
        },
        sort_keys=True,
    )

    db = _FakeScopedDB(project_id="proj_alpha")
    candidate_store = PostRunReviewCandidateStore(db)
    candidate = await candidate_store.create_candidate(
        PostRunReviewCandidateCreate(
            agent_id="keeper:proj_alpha",
            run_id="run_200",
            trace_id="trace_200",
            candidate_type="installed_skill_patch",
            summary="Patch the installed intent-classifier local copy after post-run review.",
            target_surface="installed_local_copy",
            detail_payload=InstalledSkillPatchCandidatePayload(
                target_agent_id="keeper:proj_alpha",
                skill_name="intent-classifier",
                local_path=str(project_root / local_path),
                patch_preview=patch_preview,
            ),
        )
    )

    service = InstalledSkillPatchCandidateGovernanceService(
        project_id="proj_alpha",
        workspace=tmp_path,
        db=db,
    )

    result = await service.review_candidate(
        candidate_id=candidate.candidate_id,
        approved=True,
        approved_by="pm:test",
    )

    assert result.candidate_status == "applied"
    assert result.change_status == "applied"
    assert result.affected_paths == (
        f"{local_path}/SKILL.md",
        f"{local_path}/scripts/run.py",
    )
    updated_candidate = await candidate_store.get_candidate(candidate.candidate_id)
    assert updated_candidate is not None
    assert updated_candidate.status == "applied"
    assert updated_candidate.review_count == 1
    assert updated_candidate.last_reviewed_at is not None

    change_row = await db.get_by_id("agent_changes", result.change_id)
    assert change_row is not None
    assert change_row["status"] == "applied"
    assert change_row["change_type"] == "skill_update"
    assert change_row["proposal_metadata"]["source_candidate_id"] == candidate.candidate_id
    assert change_row["proposal_metadata"]["application"]["target_lane"] == "installed_local_copy"
    assert change_row["proposal_metadata"]["application"]["template_mutation"] is False
    assert change_row["proposal_metadata"]["application"]["action"] == "edit_local_copy"
    assert "version: 1.0.1" in change_row["proposal_metadata"]["application"]["skill_markdown"]
    assert 'print("approved evolution")' in change_row["proposal_metadata"]["application"]["script_content"]
    assert "trace_id=trace_200" in change_row["diff_content"]
    assert "version: 1.0.1" in (project_root / local_path / "SKILL.md").read_text(encoding="utf-8")
    assert (
        project_root / local_path / "scripts" / "run.py"
    ).read_text(encoding="utf-8") == 'print("approved evolution")\n'


@pytest.mark.asyncio
async def test_reject_installed_skill_patch_candidate_rejects_proposal_without_mutating_local_copy(tmp_path) -> None:
    project_root = tmp_path / "proj_alpha"
    project_root.mkdir(parents=True)

    local_path = _write_installed_local_skill(
        project_root,
        target_agent_id="keeper:proj_alpha",
        runtime_name="intent-classifier",
        target_role="keeper",
    )
    baseline_fingerprint = fingerprint_skill_tree(project_root / local_path)
    (project_root / "config.yaml").write_text(
        yaml.safe_dump(
            {
                "keeper": {
                    "installed_skills": [
                        {
                            "name": "intent-classifier",
                            "template_name": "intent-classifier",
                            "version": "1.0.0",
                            "source": "builtin",
                            "local_path": local_path,
                            "materialized_fingerprint": baseline_fingerprint,
                        }
                    ]
                }
            },
            allow_unicode=True,
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    patch_preview = json.dumps(
        {
            "files": [
                {
                    "path": "scripts/run.py",
                    "replacements": [
                        {"old": 'print("baseline")\n', "new": 'print("approved evolution")\n'},
                    ],
                }
            ]
        },
        sort_keys=True,
    )

    db = _FakeScopedDB(project_id="proj_alpha")
    candidate_store = PostRunReviewCandidateStore(db)
    candidate = await candidate_store.create_candidate(
        PostRunReviewCandidateCreate(
            agent_id="keeper:proj_alpha",
            run_id="run_201",
            trace_id="trace_201",
            candidate_type="installed_skill_patch",
            summary="Patch the installed intent-classifier local copy after post-run review.",
            target_surface="installed_local_copy",
            detail_payload=InstalledSkillPatchCandidatePayload(
                target_agent_id="keeper:proj_alpha",
                skill_name="intent-classifier",
                local_path=str(project_root / local_path),
                patch_preview=patch_preview,
            ),
        )
    )

    service = InstalledSkillPatchCandidateGovernanceService(
        project_id="proj_alpha",
        workspace=tmp_path,
        db=db,
    )

    result = await service.review_candidate(
        candidate_id=candidate.candidate_id,
        approved=False,
        approved_by="pm:test",
        comment="Need a better patch.",
    )

    assert result.candidate_status == "rejected"
    assert result.change_status == "rejected"
    updated_candidate = await candidate_store.get_candidate(candidate.candidate_id)
    assert updated_candidate is not None
    assert updated_candidate.status == "rejected"
    assert updated_candidate.review_count == 1
    assert updated_candidate.last_reviewed_at is not None

    change_row = await db.get_by_id("agent_changes", result.change_id)
    assert change_row is not None
    assert change_row["status"] == "rejected"
    assert change_row["change_type"] == "skill_update"
    assert change_row["proposal_metadata"]["review"]["decision"] == "rejected"
    assert change_row["proposal_metadata"]["application"]["type"] == "skill_update"
    assert change_row["proposal_metadata"]["application"]["target_lane"] == "installed_local_copy"
    assert change_row["proposal_metadata"]["application"]["template_mutation"] is False
    assert (
        project_root / local_path / "scripts" / "run.py"
    ).read_text(encoding="utf-8") == 'print("baseline")\n'
