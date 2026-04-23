"""Tests for governed durable-fact promotion from post-run review candidates."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

import pytest

from hive.governance.post_run_review import DurableFactCandidateGovernanceService
from hive.runtime.post_run_review import (
    DurableFactCandidatePayload,
    PostRunReviewCandidateCreate,
    PostRunReviewCandidateStore,
    ReviewEvidenceRef,
)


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

    change_row = await db.get_by_id("agent_changes", result.change_id)
    assert change_row is not None
    assert change_row["status"] == "applied"
    assert change_row["proposal_metadata"]["review"]["decision"] == "approved"
    assert change_row["proposal_metadata"]["application"]["status"] == "applied"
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

    change_row = await db.get_by_id("agent_changes", result.change_id)
    assert change_row is not None
    assert change_row["status"] == "rejected"
    assert change_row["proposal_metadata"]["review"]["decision"] == "rejected"
