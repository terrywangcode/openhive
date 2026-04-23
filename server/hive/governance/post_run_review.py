"""Governed promotion helpers for post-run review candidates."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Literal

from hive.agent.scope import AgentScope
from hive.db.scoped import ScopedDB
from hive.governance.change_control import GovernedChangeService
from hive.runtime.post_run_review import (
    DurableFactCandidatePayload,
    PostRunReviewCandidateStore,
    PostRunReviewCandidateValidationError,
)


class PostRunReviewGovernanceError(RuntimeError):
    """Raised when a post-run review candidate cannot enter the governance lane."""


@dataclass(frozen=True)
class DurableFactCandidateReviewResult:
    """Outcome of reviewing and optionally promoting one durable-fact candidate."""

    candidate_id: str
    candidate_status: Literal["applied", "rejected", "failed", "noop"]
    message: str
    change_id: int | None = None
    change_status: Literal["applied", "rejected", "failed", "noop"] | None = None
    affected_paths: tuple[str, ...] = ()
    commit_hash: str | None = None


class DurableFactCandidateGovernanceService:
    """Bridge durable-fact candidates into the existing governed change flow."""

    def __init__(
        self,
        *,
        project_id: str,
        session_factory=None,
        workspace: Path | None = None,
        db: ScopedDB | Any | None = None,
        change_service: GovernedChangeService | None = None,
    ) -> None:
        scope = AgentScope(project_id=project_id, agent_id=f"governance:{project_id}")
        self.db = db or ScopedDB(scope, session_factory)
        self._candidate_store = PostRunReviewCandidateStore(self.db)
        self._change_service = change_service or GovernedChangeService(
            project_id=project_id,
            session_factory=session_factory,
            workspace=workspace,
            scope=scope,
        )
        self._change_service.db = self.db

    async def review_candidate(
        self,
        *,
        candidate_id: str,
        approved: bool,
        approved_by: str,
        comment: str | None = None,
    ) -> DurableFactCandidateReviewResult:
        candidate = await self._candidate_store.get_candidate(candidate_id)
        if candidate is None:
            return DurableFactCandidateReviewResult(
                candidate_id=candidate_id,
                candidate_status="noop",
                message=f"Candidate {candidate_id} was not found.",
            )

        if candidate.candidate_type != "durable_fact":
            raise PostRunReviewGovernanceError(
                f"Candidate {candidate_id} is {candidate.candidate_type!r}, not a durable_fact candidate."
            )
        if candidate.status != "pending":
            return DurableFactCandidateReviewResult(
                candidate_id=candidate_id,
                candidate_status="noop",
                message=f"Candidate {candidate_id} is already {candidate.status}.",
            )
        if not isinstance(candidate.detail_payload, DurableFactCandidatePayload):
            raise PostRunReviewGovernanceError(
                f"Candidate {candidate_id} is missing durable-fact payload details."
            )

        destination = _normalize_destination(candidate.detail_payload.suggested_destination)
        memory_entry = _build_memory_entry(
            candidate_id=candidate.candidate_id,
            summary=candidate.summary,
            rationale=candidate.rationale,
            fact_category=candidate.detail_payload.fact_category,
            evidence_refs=candidate.evidence_refs,
        )
        change_row = await self.db.insert(
            "agent_changes",
            agent_id=candidate.agent_id,
            change_type="prompt_update",
            description=f"Promote durable fact candidate {candidate.candidate_id} into {destination}",
            diff_content=_build_diff_preview(
                candidate_id=candidate.candidate_id,
                run_id=candidate.run_id,
                trace_id=candidate.trace_id,
                destination=destination,
                preview=memory_entry,
            ),
            proposal_risk_level=candidate.detail_payload.promotion_risk,
            proposal_auto_apply=False,
            proposal_application_safe=True,
            proposal_metadata={
                "candidate_id": candidate.candidate_id,
                "candidate_type": candidate.candidate_type,
                "target_surface": candidate.target_surface,
                "preview": {
                    "path": destination,
                    "content": memory_entry,
                },
                "application": {
                    "type": "prompt_update",
                    "path": destination,
                    "mode": "append",
                    "content": memory_entry,
                },
            },
            triggered_by="system",
            status="pending",
        )
        change_id = int(change_row["id"])
        change_result = await self._change_service.review_change(
            change_id=change_id,
            approved=approved,
            approved_by=approved_by,
            comment=comment,
        )
        candidate_status = _candidate_status_from_review(change_result.status)
        await self.db.update_one(
            "post_run_review_candidates",
            candidate_id,
            status=candidate_status,
        )
        return DurableFactCandidateReviewResult(
            candidate_id=candidate.candidate_id,
            candidate_status=candidate_status,
            message=change_result.message,
            change_id=change_id,
            change_status=change_result.status,
            affected_paths=change_result.affected_paths,
            commit_hash=change_result.commit_hash,
        )


def _normalize_destination(value: str) -> str:
    normalized = value.strip() or "MEMORY.md"
    candidate = PurePosixPath(normalized)
    if candidate.is_absolute() or ".." in candidate.parts:
        raise PostRunReviewGovernanceError(f"Unsupported durable-memory destination {value!r}.")
    if candidate.as_posix() == ".":
        raise PostRunReviewGovernanceError("Durable-memory destination must not be empty.")
    return candidate.as_posix()


def _build_memory_entry(
    *,
    candidate_id: str,
    summary: str,
    rationale: str | None,
    fact_category: str,
    evidence_refs: tuple[Any, ...],
) -> str:
    lines = [
        f"- [post-run-review:{candidate_id}] {summary}",
        f"  - fact_category: {fact_category}",
    ]
    if rationale:
        lines.append(f"  - rationale: {rationale}")
    if evidence_refs:
        joined = ", ".join(ref.ref_id for ref in evidence_refs)
        lines.append(f"  - evidence_refs: {joined}")
    return "\n".join(lines) + "\n"


def _build_diff_preview(
    *,
    candidate_id: str,
    run_id: str | None,
    trace_id: str,
    destination: str,
    preview: str,
) -> str:
    lines = [
        f"candidate_id={candidate_id}",
        f"run_id={run_id or ''}",
        f"trace_id={trace_id}",
        f"path={destination}",
        "",
        preview.rstrip(),
    ]
    return "\n".join(lines)


def _candidate_status_from_review(value: str) -> Literal["applied", "rejected", "failed", "noop"]:
    if value == "applied":
        return "applied"
    if value == "rejected":
        return "rejected"
    if value == "failed":
        return "failed"
    if value == "noop":
        return "noop"
    raise PostRunReviewCandidateValidationError(f"Unsupported change review status {value!r}.")
