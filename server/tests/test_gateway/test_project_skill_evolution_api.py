"""Tests for Skill Evolution semantic API aliases over post-run review."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import hive.gateway.api.projects as projects_api
from hive.gateway.api.projects import get_current_user, get_db_session, get_workspace, router
from hive.runtime.post_run_review import (
    DurableFactCandidatePayload,
    PostRunReviewCandidateRecord,
    PostRunReviewQueueSummary,
    PostRunReviewQueueTypeStats,
    ReviewEvidenceRef,
)


def _async_gen(value: object):
    async def _gen():
        yield value

    return _gen


def _make_app(session: object | None = None) -> FastAPI:
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen(session or AsyncMock())
    app.dependency_overrides[get_workspace] = lambda: Path("/tmp/openhive-test-workspace")
    return app


def _make_project() -> MagicMock:
    project = MagicMock()
    project.id = "proj1"
    project.name = "Project One"
    project.pm_user_id = "ou_pm1"
    project.status = "active"
    return project


def _make_candidate(*, status: str = "pending") -> PostRunReviewCandidateRecord:
    return PostRunReviewCandidateRecord(
        candidate_id="candidate-1",
        project_id="proj1",
        agent_id="keeper:proj1",
        run_id="run-1",
        trace_id="trace-1",
        candidate_type="durable_fact",
        status=status,
        state_classification="runtime_continuity",
        summary="Remember the PM preference.",
        rationale="The run used explicit durable language.",
        evidence_refs=(
            ReviewEvidenceRef(
                ref_type="run_event",
                ref_id="run-1:input",
                label="input",
                excerpt="Please remember the Friday deadline.",
            ),
        ),
        target_surface="project_memory",
        confidence=0.72,
        source_message_count=2,
        source_tool_result_count=1,
        review_count=0,
        last_reviewed_at=None,
        expires_at=datetime(2026, 4, 25, 9, 0, 0),
        expired_at=None,
        detail_payload=DurableFactCandidatePayload(
            suggested_destination="MEMORY.md",
            fact_category="operator_preference",
            promotion_risk="low",
        ),
        detail_payload_ref=None,
        created_at=datetime(2026, 4, 23, 9, 0, 0),
    )


def _make_summary() -> PostRunReviewQueueSummary:
    return PostRunReviewQueueSummary(
        generated_at=datetime(2026, 4, 23, 10, 0, 0),
        total_pending=1,
        total_stale=0,
        total_expired=0,
        type_stats=(
            PostRunReviewQueueTypeStats(
                candidate_type="durable_fact",
                total_count=1,
                pending_count=1,
                reviewed_count=0,
                promoted_count=0,
                rejected_count=0,
                failed_count=0,
                expired_count=0,
                stale_count=0,
                promotion_rate=0.0,
            ),
        ),
    )


@pytest.mark.asyncio
async def test_list_project_skill_evolution_candidates_returns_semantic_records() -> None:
    store = MagicMock()
    store.list_candidates = AsyncMock(return_value=[_make_candidate()])
    lifecycle = MagicMock()
    lifecycle.expire_stale_candidates = AsyncMock(return_value=())
    services = MagicMock(store=store, lifecycle=lifecycle)

    with (
        patch.object(projects_api, "_get_project_for_user", AsyncMock(return_value=_make_project())),
        patch.object(projects_api, "_build_project_post_run_review_services", return_value=services),
    ):
        response = TestClient(_make_app()).get(
            "/api/projects/proj1/skill-evolution/candidates"
            "?status=pending&candidate_type=durable_fact&run_id=run-1&limit=5"
        )

    assert response.status_code == 200
    body = response.json()
    assert body[0]["candidate_id"] == "candidate-1"
    assert body[0]["candidate_type"] == "durable_fact"
    assert body[0]["detail_payload"]["payload_type"] == "durable_fact"
    store.list_candidates.assert_awaited_once_with(
        run_id="run-1",
        status="pending",
        candidate_type="durable_fact",
        limit=5,
    )


@pytest.mark.asyncio
async def test_get_project_skill_evolution_summary_returns_semantic_stats() -> None:
    lifecycle = MagicMock()
    lifecycle.expire_stale_candidates = AsyncMock(return_value=())
    lifecycle.summarize_queue = AsyncMock(return_value=_make_summary())
    services = MagicMock(store=MagicMock(), lifecycle=lifecycle)

    with (
        patch.object(projects_api, "_get_project_for_user", AsyncMock(return_value=_make_project())),
        patch.object(projects_api, "_build_project_post_run_review_services", return_value=services),
    ):
        response = TestClient(_make_app()).get("/api/projects/proj1/skill-evolution/summary")

    assert response.status_code == 200
    body = response.json()
    assert body["total_pending"] == 1
    assert body["type_stats"][0]["candidate_type"] == "durable_fact"
    lifecycle.summarize_queue.assert_awaited_once_with()


@pytest.mark.asyncio
async def test_review_project_skill_evolution_candidate_applies_durable_fact() -> None:
    candidate = _make_candidate()
    reviewed_candidate = _make_candidate(status="applied")
    store = MagicMock()
    store.get_candidate = AsyncMock(side_effect=[candidate, reviewed_candidate])
    durable_fact_governance = MagicMock()
    durable_fact_governance.review_candidate = AsyncMock(
        return_value=SimpleNamespace(
            candidate_status="applied",
            message="Applied memory promotion.",
            change_id=12,
            change_status="applied",
            affected_paths=("proj1/MEMORY.md",),
            commit_hash="abc123",
        )
    )
    services = MagicMock(
        store=store,
        lifecycle=MagicMock(expire_stale_candidates=AsyncMock(return_value=())),
        durable_fact_governance=durable_fact_governance,
    )

    with (
        patch.object(projects_api, "_get_project_for_user", AsyncMock(return_value=_make_project())),
        patch.object(projects_api, "_build_project_post_run_review_services", return_value=services),
    ):
        response = TestClient(_make_app()).post(
            "/api/projects/proj1/skill-evolution/candidates/candidate-1/review",
            json={"approved": True, "comment": "Promote it."},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["candidate_type"] == "durable_fact"
    assert body["result_status"] == "applied"
    assert body["reviewed_candidate"]["status"] == "applied"
    durable_fact_governance.review_candidate.assert_awaited_once_with(
        candidate_id="candidate-1",
        approved=True,
        approved_by="ou_pm1",
        comment="Promote it.",
    )
