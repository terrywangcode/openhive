"""Tests for typed post-run review candidate storage."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

import pytest

from hive.runtime.post_run_review import (
    ContinuityNoteCandidatePayload,
    DurableFactCandidatePayload,
    PostRunReviewCandidateCreate,
    PostRunReviewCandidateStore,
    PostRunReviewCandidateValidationError,
    PostRunReviewEmitter,
    PostRunReviewInput,
    PostRunReviewLifecycleService,
    ReviewEvidenceRef,
)


class _FakeScopedDB:
    def __init__(self, project_id: str) -> None:
        self._project_id = project_id
        self._tables: dict[str, list[dict[str, Any]]] = defaultdict(list)

    async def insert(self, table: str, **data: object) -> dict:
        row = dict(data)
        row["project_id"] = self._project_id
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
async def test_create_and_get_candidate_persists_runtime_continuity_state() -> None:
    store = PostRunReviewCandidateStore(_FakeScopedDB(project_id="proj_alpha"))

    created = await store.create_candidate(
        PostRunReviewCandidateCreate(
            agent_id="keeper:proj_alpha",
            run_id="run_001",
            trace_id="trace_001",
            candidate_type="durable_fact",
            summary="Record the PM's preferred review window.",
            rationale="The same preference appeared across multiple messages in the completed run.",
            evidence_refs=(
                ReviewEvidenceRef(
                    ref_type="conversation_message",
                    ref_id="msg_001",
                    label="pm request",
                    excerpt="Please schedule review summaries before 10am.",
                ),
            ),
            target_surface="project_memory",
            confidence=0.82,
            source_message_count=4,
            source_tool_result_count=1,
            detail_payload=DurableFactCandidatePayload(
                suggested_destination="MEMORY.md",
                fact_category="operator_preference",
                promotion_risk="low",
            ),
            detail_payload_ref="runtime://post-run-review/run_001/candidate_1",
        )
    )

    fetched = await store.get_candidate(created.candidate_id)

    assert fetched == created
    assert created.project_id == "proj_alpha"
    assert created.state_classification == "runtime_continuity"
    assert created.status == "pending"
    assert isinstance(created.detail_payload, DurableFactCandidatePayload)
    assert created.detail_payload.suggested_destination == "MEMORY.md"
    assert created.detail_payload_ref == "runtime://post-run-review/run_001/candidate_1"


@pytest.mark.asyncio
async def test_list_candidates_filters_by_run_and_status_newest_first() -> None:
    db = _FakeScopedDB(project_id="proj_alpha")
    store = PostRunReviewCandidateStore(db)

    first = await store.create_candidate(
        PostRunReviewCandidateCreate(
            agent_id="keeper:proj_alpha",
            run_id="run_shared",
            trace_id="trace_001",
            candidate_type="continuity_note",
            summary="Keep the release checklist visible for the next follow-up.",
            target_surface="session_continuity",
            detail_payload=ContinuityNoteCandidatePayload(note_class="follow_up"),
        )
    )
    second = await store.create_candidate(
        PostRunReviewCandidateCreate(
            agent_id="keeper:proj_alpha",
            run_id="run_shared",
            trace_id="trace_002",
            candidate_type="durable_fact",
            summary="Remember that the PM wants red-team notes in the weekly digest.",
            target_surface="project_memory",
            status="approved",
            detail_payload=DurableFactCandidatePayload(
                suggested_destination="memory/2026-04-23.md",
                fact_category="reporting_preference",
                promotion_risk="medium",
            ),
        )
    )

    other_run = await store.create_candidate(
        PostRunReviewCandidateCreate(
            agent_id="keeper:proj_alpha",
            run_id="run_other",
            trace_id="trace_003",
            candidate_type="continuity_note",
            summary="Separate run for filtering coverage.",
            target_surface="session_continuity",
        )
    )

    rows = db._tables["post_run_review_candidates"]
    rows[0]["created_at"] = datetime(2026, 4, 23, 8, 0, 0, tzinfo=UTC).replace(tzinfo=None)
    rows[1]["created_at"] = datetime(2026, 4, 23, 8, 5, 0, tzinfo=UTC).replace(tzinfo=None)
    rows[2]["created_at"] = datetime(2026, 4, 23, 7, 0, 0, tzinfo=UTC).replace(tzinfo=None)

    shared_rows = await store.list_candidates(run_id="run_shared")
    approved_rows = await store.list_candidates(status="approved")

    assert [item.candidate_id for item in shared_rows] == [second.candidate_id, first.candidate_id]
    assert [item.candidate_id for item in approved_rows] == [second.candidate_id]
    assert all(item.run_id == "run_shared" for item in shared_rows)
    assert other_run.candidate_id not in {item.candidate_id for item in shared_rows}


@pytest.mark.asyncio
async def test_create_candidate_rejects_mismatched_detail_payload() -> None:
    store = PostRunReviewCandidateStore(_FakeScopedDB(project_id="proj_alpha"))

    with pytest.raises(PostRunReviewCandidateValidationError, match="durable_fact candidates require"):
        await store.create_candidate(
            PostRunReviewCandidateCreate(
                agent_id="keeper:proj_alpha",
                run_id="run_001",
                trace_id="trace_001",
                candidate_type="durable_fact",
                summary="Bad payload type should fail loudly.",
                target_surface="project_memory",
                detail_payload=ContinuityNoteCandidatePayload(note_class="wrong"),
            )
        )


@pytest.mark.asyncio
async def test_emitter_builds_bounded_candidates_for_completed_run() -> None:
    db = _FakeScopedDB(project_id="proj_alpha")
    emitter = PostRunReviewEmitter(PostRunReviewCandidateStore(db))

    execution = await emitter.emit_for_completed_run(
        PostRunReviewInput(
            project_id="proj_alpha",
            agent_id="keeper:proj_alpha",
            run_id="run_002",
            trace_id="trace_002",
            input_text="Remember that the PM prefers the weekly digest before Friday noon.",
            response_text="Next steps: follow up with the PM after the draft ships.",
            source_message_count=5,
            source_tool_result_count=1,
            tool_artifact_ids=("artifact_001",),
        )
    )

    assert execution.outcome == "emitted"
    assert execution.emitted_count == 2
    assert execution.candidate_types == ("durable_fact", "continuity_note")

    rows = await PostRunReviewCandidateStore(db).list_candidates(run_id="run_002")
    assert [row.candidate_type for row in rows] == ["continuity_note", "durable_fact"]
    assert rows[0].source_tool_result_count == 1
    assert rows[0].evidence_refs[-1].ref_id == "artifact_001"


@pytest.mark.asyncio
async def test_emitter_skips_when_completed_run_has_no_candidate_signals() -> None:
    db = _FakeScopedDB(project_id="proj_alpha")
    emitter = PostRunReviewEmitter(PostRunReviewCandidateStore(db))

    execution = await emitter.emit_for_completed_run(
        PostRunReviewInput(
            project_id="proj_alpha",
            agent_id="keeper:proj_alpha",
            run_id="run_003",
            trace_id="trace_003",
            input_text="Thanks for the update.",
            response_text="Done.",
            source_message_count=2,
            source_tool_result_count=0,
        )
    )

    assert execution.outcome == "skipped"
    assert execution.reason == "no_candidate_signals"
    assert execution.emitted_count == 0


@pytest.mark.asyncio
async def test_record_review_updates_last_reviewed_at_and_review_count() -> None:
    db = _FakeScopedDB(project_id="proj_alpha")
    store = PostRunReviewCandidateStore(db)
    candidate = await store.create_candidate(
        PostRunReviewCandidateCreate(
            agent_id="keeper:proj_alpha",
            run_id="run_004",
            trace_id="trace_004",
            candidate_type="continuity_note",
            summary="Track a follow-up action.",
            target_surface="session_continuity",
        )
    )

    reviewed = await store.record_review(
        candidate.candidate_id,
        status="approved",
        reviewed_at=datetime(2026, 4, 23, 9, 0, 0),
    )

    assert reviewed is not None
    assert reviewed.status == "approved"
    assert reviewed.review_count == 1
    assert reviewed.last_reviewed_at == datetime(2026, 4, 23, 9, 0, 0)


@pytest.mark.asyncio
async def test_lifecycle_service_summarizes_queue_and_promotion_rate() -> None:
    db = _FakeScopedDB(project_id="proj_alpha")
    store = PostRunReviewCandidateStore(db)
    lifecycle = PostRunReviewLifecycleService(store)

    pending = await store.create_candidate(
        PostRunReviewCandidateCreate(
            agent_id="keeper:proj_alpha",
            run_id="run_a",
            trace_id="trace_a",
            candidate_type="durable_fact",
            summary="Pending durable fact.",
            target_surface="project_memory",
        )
    )
    approved = await store.create_candidate(
        PostRunReviewCandidateCreate(
            agent_id="keeper:proj_alpha",
            run_id="run_b",
            trace_id="trace_b",
            candidate_type="durable_fact",
            summary="Approved durable fact.",
            target_surface="project_memory",
        )
    )
    rejected = await store.create_candidate(
        PostRunReviewCandidateCreate(
            agent_id="keeper:proj_alpha",
            run_id="run_c",
            trace_id="trace_c",
            candidate_type="installed_skill_patch",
            summary="Rejected patch proposal.",
            target_surface="installed_local_copy",
        )
    )

    db._tables["post_run_review_candidates"][0]["created_at"] = datetime(2026, 4, 1, 9, 0, 0)
    db._tables["post_run_review_candidates"][0]["expires_at"] = datetime(2026, 4, 10, 9, 0, 0)
    await store.record_review(approved.candidate_id, status="applied", reviewed_at=datetime(2026, 4, 20, 9, 0, 0))
    await store.record_review(rejected.candidate_id, status="rejected", reviewed_at=datetime(2026, 4, 21, 9, 0, 0))

    summary = await lifecycle.summarize_queue(now=datetime(2026, 4, 23, 9, 0, 0))

    durable_stats = next(item for item in summary.type_stats if item.candidate_type == "durable_fact")
    patch_stats = next(item for item in summary.type_stats if item.candidate_type == "installed_skill_patch")

    assert summary.total_pending == 1
    assert summary.total_stale == 1
    assert durable_stats.pending_count == 1
    assert durable_stats.promoted_count == 1
    assert durable_stats.promotion_rate == 1.0
    assert patch_stats.rejected_count == 1
    assert patch_stats.promotion_rate == 0.0
    assert pending.candidate_id in {
        row["id"]
        for row in db._tables["post_run_review_candidates"]
        if row.get("status") == "pending"
    }


@pytest.mark.asyncio
async def test_lifecycle_service_expires_pending_candidates_cleanly() -> None:
    db = _FakeScopedDB(project_id="proj_alpha")
    store = PostRunReviewCandidateStore(db)
    lifecycle = PostRunReviewLifecycleService(store)

    candidate = await store.create_candidate(
        PostRunReviewCandidateCreate(
            agent_id="keeper:proj_alpha",
            run_id="run_d",
            trace_id="trace_d",
            candidate_type="continuity_note",
            summary="Expire this candidate.",
            target_surface="session_continuity",
        )
    )
    db._tables["post_run_review_candidates"][0]["expires_at"] = datetime(2026, 4, 20, 9, 0, 0)

    expired_ids = await lifecycle.expire_stale_candidates(now=datetime(2026, 4, 23, 9, 0, 0))
    expired = await store.get_candidate(candidate.candidate_id)

    assert expired_ids == (candidate.candidate_id,)
    assert expired is not None
    assert expired.status == "expired"
    assert expired.expired_at == datetime(2026, 4, 23, 9, 0, 0)
