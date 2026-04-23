"""Typed storage helpers for governed post-run review candidates."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Literal, Protocol

CandidateType = Literal["durable_fact", "installed_skill_patch", "continuity_note"]
CandidateStatus = Literal["pending", "approved", "rejected", "applied", "failed", "expired"]
EvidenceRefType = Literal["message", "conversation_message", "run_event", "tool_artifact", "memory_entry"]
PromotionRisk = Literal["low", "medium", "high"]
StateClassification = Literal["runtime_continuity"]
ReviewOutcome = Literal["emitted", "skipped"]

RUNTIME_CONTINUITY_STATE: StateClassification = "runtime_continuity"
DEFAULT_CANDIDATE_TTL = timedelta(days=14)
DEFAULT_STALE_AFTER = timedelta(days=7)
DEFERRED_RUNTIME_CANDIDATE_TYPES: tuple[CandidateType, ...] = ("installed_skill_patch",)
_DURABLE_FACT_PATTERNS = (
    re.compile(r"\bremember\b", re.IGNORECASE),
    re.compile(r"\bprefer(?:s|red)?\b", re.IGNORECASE),
    re.compile(r"\bmust\b", re.IGNORECASE),
    re.compile(r"\bnever\b", re.IGNORECASE),
    re.compile(r"\balways\b", re.IGNORECASE),
)
_FOLLOW_UP_PATTERNS = (
    re.compile(r"\bfollow[- ]up\b", re.IGNORECASE),
    re.compile(r"\bnext step(?:s)?\b", re.IGNORECASE),
    re.compile(r"\bpending\b", re.IGNORECASE),
    re.compile(r"\btodo\b", re.IGNORECASE),
    re.compile(r"\bremaining\b", re.IGNORECASE),
)


class PostRunReviewCandidateValidationError(ValueError):
    """Raised when a candidate request is malformed or mismatched."""


@dataclass(frozen=True)
class ReviewEvidenceRef:
    """One bounded pointer back to the run material that motivated a candidate."""

    ref_type: EvidenceRefType
    ref_id: str
    label: str | None = None
    excerpt: str | None = None


@dataclass(frozen=True)
class DurableFactCandidatePayload:
    """Typed detail payload for one durable-fact review candidate."""

    suggested_destination: str
    fact_category: str
    promotion_risk: PromotionRisk


@dataclass(frozen=True)
class InstalledSkillPatchCandidatePayload:
    """Typed detail payload for one installed local-copy patch candidate."""

    target_agent_id: str
    skill_name: str
    local_path: str
    patch_preview: str


@dataclass(frozen=True)
class ContinuityNoteCandidatePayload:
    """Typed detail payload for a lower-trust continuity hint."""

    note_class: str | None = None


type CandidateDetailPayload = (
    DurableFactCandidatePayload | InstalledSkillPatchCandidatePayload | ContinuityNoteCandidatePayload | None
)


@dataclass(frozen=True)
class PostRunReviewCandidateCreate:
    """Creation contract for one persisted post-run review candidate."""

    agent_id: str
    trace_id: str
    candidate_type: CandidateType
    summary: str
    target_surface: str
    run_id: str | None = None
    rationale: str | None = None
    evidence_refs: tuple[ReviewEvidenceRef, ...] = ()
    confidence: float | None = None
    source_message_count: int = 0
    source_tool_result_count: int = 0
    detail_payload: CandidateDetailPayload = None
    detail_payload_ref: str | None = None
    status: CandidateStatus = "pending"


@dataclass(frozen=True)
class PostRunReviewCandidateRecord:
    """Typed runtime-managed continuity record for one review candidate."""

    candidate_id: str
    project_id: str
    agent_id: str
    run_id: str | None
    trace_id: str
    candidate_type: CandidateType
    status: CandidateStatus
    state_classification: StateClassification
    summary: str
    rationale: str | None
    evidence_refs: tuple[ReviewEvidenceRef, ...]
    target_surface: str
    confidence: float | None
    source_message_count: int
    source_tool_result_count: int
    review_count: int
    last_reviewed_at: datetime | None
    expires_at: datetime | None
    expired_at: datetime | None
    detail_payload: CandidateDetailPayload
    detail_payload_ref: str | None
    created_at: datetime


@dataclass(frozen=True)
class PostRunReviewQueueTypeStats:
    """Aggregated queue health metrics for one candidate type."""

    candidate_type: CandidateType
    total_count: int
    pending_count: int
    reviewed_count: int
    promoted_count: int
    rejected_count: int
    failed_count: int
    expired_count: int
    stale_count: int
    promotion_rate: float


@dataclass(frozen=True)
class PostRunReviewQueueSummary:
    """Bounded queue summary for operator lifecycle visibility."""

    generated_at: datetime
    total_pending: int
    total_stale: int
    total_expired: int
    type_stats: tuple[PostRunReviewQueueTypeStats, ...]


@dataclass(frozen=True)
class PostRunReviewInput:
    """Bounded completed-run context used for safe post-run review generation."""

    project_id: str
    agent_id: str
    run_id: str
    trace_id: str
    input_text: str
    response_text: str
    source_message_count: int
    source_tool_result_count: int
    tool_artifact_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class PostRunReviewExecution:
    """Outcome of one bounded post-run review attempt."""

    outcome: ReviewOutcome
    reason: str
    emitted_count: int
    candidate_ids: tuple[str, ...] = ()
    candidate_types: tuple[CandidateType, ...] = ()


class _CandidateDB(Protocol):
    async def insert(self, table: str, **data: object) -> dict: ...

    async def query(self, table: str, **filters: object) -> list[dict]: ...

    async def get_by_id(self, table: str, row_id: object) -> dict | None: ...

    async def update_one(self, table: str, row_id: object, **data: object) -> object: ...


class PostRunReviewCandidateStore:
    """Persist and read typed post-run review candidates through ScopedDB."""

    def __init__(self, db: _CandidateDB) -> None:
        self._db = db

    async def create_candidate(self, request: PostRunReviewCandidateCreate) -> PostRunReviewCandidateRecord:
        self._validate_request(request)
        created_at = _naive_utc_now()
        row = await self._db.insert(
            "post_run_review_candidates",
            id=uuid.uuid4().hex,
            agent_id=request.agent_id,
            run_id=request.run_id,
            trace_id=request.trace_id,
            candidate_type=request.candidate_type,
            status=request.status,
            state_classification=RUNTIME_CONTINUITY_STATE,
            summary=request.summary.strip(),
            rationale=request.rationale.strip() if request.rationale else None,
            evidence_refs=[self._serialize_evidence_ref(item) for item in request.evidence_refs],
            target_surface=request.target_surface.strip(),
            confidence=request.confidence,
            source_message_count=request.source_message_count,
            source_tool_result_count=request.source_tool_result_count,
            review_count=0,
            last_reviewed_at=None,
            expires_at=created_at + DEFAULT_CANDIDATE_TTL,
            expired_at=None,
            detail_payload=self._serialize_detail_payload(request.candidate_type, request.detail_payload),
            detail_payload_ref=request.detail_payload_ref.strip() if request.detail_payload_ref else None,
            created_at=created_at,
        )
        return self._to_record(row)

    async def get_candidate(self, candidate_id: str) -> PostRunReviewCandidateRecord | None:
        row = await self._db.get_by_id("post_run_review_candidates", candidate_id)
        if row is None:
            return None
        return self._to_record(row)

    async def list_candidates(
        self,
        *,
        run_id: str | None = None,
        status: CandidateStatus | None = None,
        candidate_type: CandidateType | None = None,
        limit: int | None = None,
    ) -> list[PostRunReviewCandidateRecord]:
        filters: dict[str, object] = {}
        if run_id is not None:
            filters["run_id"] = run_id
        if status is not None:
            filters["status"] = status
        if candidate_type is not None:
            filters["candidate_type"] = candidate_type
        rows = await self._db.query("post_run_review_candidates", **filters)
        records = [self._to_record(row) for row in rows]
        records.sort(key=lambda item: (item.created_at, item.candidate_id), reverse=True)
        if limit is not None:
            return records[:limit]
        return records

    async def record_review(
        self,
        candidate_id: str,
        *,
        status: CandidateStatus,
        reviewed_at: datetime | None = None,
    ) -> PostRunReviewCandidateRecord | None:
        row = await self._db.get_by_id("post_run_review_candidates", candidate_id)
        if row is None:
            return None
        when = reviewed_at or _naive_utc_now()
        await self._db.update_one(
            "post_run_review_candidates",
            candidate_id,
            status=status,
            review_count=int(row.get("review_count", 0)) + 1,
            last_reviewed_at=when,
            expired_at=when if status == "expired" else row.get("expired_at"),
        )
        updated = await self._db.get_by_id("post_run_review_candidates", candidate_id)
        return None if updated is None else self._to_record(updated)

    async def expire_candidate(
        self,
        candidate_id: str,
        *,
        expired_at: datetime | None = None,
    ) -> PostRunReviewCandidateRecord | None:
        row = await self._db.get_by_id("post_run_review_candidates", candidate_id)
        if row is None:
            return None
        when = expired_at or _naive_utc_now()
        await self._db.update_one(
            "post_run_review_candidates",
            candidate_id,
            status="expired",
            expired_at=when,
        )
        updated = await self._db.get_by_id("post_run_review_candidates", candidate_id)
        return None if updated is None else self._to_record(updated)

    def _validate_request(self, request: PostRunReviewCandidateCreate) -> None:
        if not request.agent_id.strip():
            raise PostRunReviewCandidateValidationError("agent_id must not be empty.")
        if not request.trace_id.strip():
            raise PostRunReviewCandidateValidationError("trace_id must not be empty.")
        if not request.summary.strip():
            raise PostRunReviewCandidateValidationError("summary must not be empty.")
        if not request.target_surface.strip():
            raise PostRunReviewCandidateValidationError("target_surface must not be empty.")
        if request.confidence is not None and not 0.0 <= request.confidence <= 1.0:
            raise PostRunReviewCandidateValidationError("confidence must be between 0.0 and 1.0.")
        if request.source_message_count < 0:
            raise PostRunReviewCandidateValidationError("source_message_count must be non-negative.")
        if request.source_tool_result_count < 0:
            raise PostRunReviewCandidateValidationError("source_tool_result_count must be non-negative.")
        self._serialize_detail_payload(request.candidate_type, request.detail_payload)

    @staticmethod
    def _serialize_evidence_ref(item: ReviewEvidenceRef) -> dict[str, str]:
        if not item.ref_id.strip():
            raise PostRunReviewCandidateValidationError("Evidence refs must include a non-empty ref_id.")
        payload = {
            "ref_type": item.ref_type,
            "ref_id": item.ref_id.strip(),
        }
        if item.label:
            payload["label"] = item.label.strip()
        if item.excerpt:
            payload["excerpt"] = item.excerpt.strip()
        return payload

    def _serialize_detail_payload(
        self,
        candidate_type: CandidateType,
        payload: CandidateDetailPayload,
    ) -> dict[str, str] | None:
        if payload is None:
            return None
        if candidate_type == "durable_fact":
            if not isinstance(payload, DurableFactCandidatePayload):
                raise PostRunReviewCandidateValidationError(
                    "durable_fact candidates require DurableFactCandidatePayload details."
                )
            if not payload.suggested_destination.strip() or not payload.fact_category.strip():
                raise PostRunReviewCandidateValidationError(
                    "durable_fact candidates require suggested_destination and fact_category."
                )
            return {
                "suggested_destination": payload.suggested_destination.strip(),
                "fact_category": payload.fact_category.strip(),
                "promotion_risk": payload.promotion_risk,
            }
        if candidate_type == "installed_skill_patch":
            if not isinstance(payload, InstalledSkillPatchCandidatePayload):
                raise PostRunReviewCandidateValidationError(
                    "installed_skill_patch candidates require InstalledSkillPatchCandidatePayload details."
                )
            required = (
                payload.target_agent_id.strip(),
                payload.skill_name.strip(),
                payload.local_path.strip(),
                payload.patch_preview.strip(),
            )
            if not all(required):
                raise PostRunReviewCandidateValidationError(
                    "installed_skill_patch candidates require target_agent_id, "
                    "skill_name, local_path, and patch_preview."
                )
            return {
                "target_agent_id": payload.target_agent_id.strip(),
                "skill_name": payload.skill_name.strip(),
                "local_path": payload.local_path.strip(),
                "patch_preview": payload.patch_preview,
            }
        if candidate_type == "continuity_note":
            if not isinstance(payload, ContinuityNoteCandidatePayload):
                raise PostRunReviewCandidateValidationError(
                    "continuity_note candidates require ContinuityNoteCandidatePayload details."
                )
            if payload.note_class is None:
                return {}
            return {"note_class": payload.note_class.strip()}
        raise PostRunReviewCandidateValidationError(f"Unsupported candidate_type {candidate_type!r}.")

    def _to_record(self, row: dict) -> PostRunReviewCandidateRecord:
        candidate_type = self._coerce_candidate_type(row.get("candidate_type"))
        detail_payload = self._deserialize_detail_payload(candidate_type, row.get("detail_payload"))
        return PostRunReviewCandidateRecord(
            candidate_id=str(row["id"]),
            project_id=str(row["project_id"]),
            agent_id=str(row["agent_id"]),
            run_id=self._optional_str(row.get("run_id")),
            trace_id=str(row["trace_id"]),
            candidate_type=candidate_type,
            status=self._coerce_status(row.get("status")),
            state_classification=self._coerce_state_classification(row.get("state_classification")),
            summary=str(row["summary"]),
            rationale=self._optional_str(row.get("rationale")),
            evidence_refs=self._deserialize_evidence_refs(row.get("evidence_refs")),
            target_surface=str(row["target_surface"]),
            confidence=self._coerce_confidence(row.get("confidence")),
            source_message_count=int(row.get("source_message_count", 0)),
            source_tool_result_count=int(row.get("source_tool_result_count", 0)),
            review_count=int(row.get("review_count", 0)),
            last_reviewed_at=self._coerce_optional_datetime(row.get("last_reviewed_at")),
            expires_at=self._coerce_optional_datetime(row.get("expires_at")),
            expired_at=self._coerce_optional_datetime(row.get("expired_at")),
            detail_payload=detail_payload,
            detail_payload_ref=self._optional_str(row.get("detail_payload_ref")),
            created_at=self._coerce_created_at(row.get("created_at")),
        )

    @staticmethod
    def _deserialize_evidence_refs(raw_value: object) -> tuple[ReviewEvidenceRef, ...]:
        if not isinstance(raw_value, list):
            return ()
        refs: list[ReviewEvidenceRef] = []
        for item in raw_value:
            if not isinstance(item, dict):
                continue
            ref_type = item.get("ref_type")
            ref_id = item.get("ref_id")
            if not isinstance(ref_type, str) or not isinstance(ref_id, str):
                continue
            refs.append(
                ReviewEvidenceRef(
                    ref_type=ref_type,  # type: ignore[arg-type]
                    ref_id=ref_id,
                    label=item.get("label") if isinstance(item.get("label"), str) else None,
                    excerpt=item.get("excerpt") if isinstance(item.get("excerpt"), str) else None,
                )
            )
        return tuple(refs)

    def _deserialize_detail_payload(
        self,
        candidate_type: CandidateType,
        raw_value: object,
    ) -> CandidateDetailPayload:
        if raw_value is None:
            return None
        if not isinstance(raw_value, dict):
            raise PostRunReviewCandidateValidationError("detail_payload must deserialize from a dict payload.")
        if candidate_type == "durable_fact":
            return DurableFactCandidatePayload(
                suggested_destination=str(raw_value["suggested_destination"]),
                fact_category=str(raw_value["fact_category"]),
                promotion_risk=self._coerce_promotion_risk(raw_value.get("promotion_risk")),
            )
        if candidate_type == "installed_skill_patch":
            return InstalledSkillPatchCandidatePayload(
                target_agent_id=str(raw_value["target_agent_id"]),
                skill_name=str(raw_value["skill_name"]),
                local_path=str(raw_value["local_path"]),
                patch_preview=str(raw_value["patch_preview"]),
            )
        if candidate_type == "continuity_note":
            note_class = raw_value.get("note_class")
            return ContinuityNoteCandidatePayload(
                note_class=str(note_class) if isinstance(note_class, str) else None
            )
        raise PostRunReviewCandidateValidationError(f"Unsupported candidate_type {candidate_type!r}.")

    @staticmethod
    def _optional_str(value: object) -> str | None:
        if not isinstance(value, str):
            return None
        normalized = value.strip()
        return normalized or None

    @staticmethod
    def _coerce_candidate_type(value: object) -> CandidateType:
        allowed: tuple[CandidateType, ...] = ("durable_fact", "installed_skill_patch", "continuity_note")
        if value not in allowed:
            raise PostRunReviewCandidateValidationError(f"Unsupported candidate_type {value!r}.")
        return value

    @staticmethod
    def _coerce_status(value: object) -> CandidateStatus:
        allowed: tuple[CandidateStatus, ...] = ("pending", "approved", "rejected", "applied", "failed", "expired")
        if value not in allowed:
            raise PostRunReviewCandidateValidationError(f"Unsupported candidate status {value!r}.")
        return value

    @staticmethod
    def _coerce_state_classification(value: object) -> StateClassification:
        if value != RUNTIME_CONTINUITY_STATE:
            raise PostRunReviewCandidateValidationError(
                f"Unsupported state classification {value!r}; expected {RUNTIME_CONTINUITY_STATE!r}."
            )
        return RUNTIME_CONTINUITY_STATE

    @staticmethod
    def _coerce_promotion_risk(value: object) -> PromotionRisk:
        allowed: tuple[PromotionRisk, ...] = ("low", "medium", "high")
        if value not in allowed:
            raise PostRunReviewCandidateValidationError(f"Unsupported promotion_risk {value!r}.")
        return value

    @staticmethod
    def _coerce_confidence(value: object) -> float | None:
        if value is None:
            return None
        if isinstance(value, Decimal):
            return float(value)
        if isinstance(value, (int, float)):
            return float(value)
        raise PostRunReviewCandidateValidationError(f"Unsupported confidence value {value!r}.")

    @staticmethod
    def _coerce_created_at(value: object) -> datetime:
        if not isinstance(value, datetime):
            raise PostRunReviewCandidateValidationError("created_at must be a datetime.")
        return value

    @staticmethod
    def _coerce_optional_datetime(value: object) -> datetime | None:
        if value is None:
            return None
        if not isinstance(value, datetime):
            raise PostRunReviewCandidateValidationError("Lifecycle timestamps must be datetimes when present.")
        return value


class PostRunReviewEmitter:
    """Build bounded runtime-native candidates after a completed run."""

    def __init__(self, store: PostRunReviewCandidateStore) -> None:
        self._store = store

    async def emit_for_completed_run(self, review_input: PostRunReviewInput) -> PostRunReviewExecution:
        requests = self._build_requests(review_input)
        if not requests:
            return PostRunReviewExecution(
                outcome="skipped",
                reason="no_candidate_signals",
                emitted_count=0,
            )

        records = [await self._store.create_candidate(request) for request in requests]
        return PostRunReviewExecution(
            outcome="emitted",
            reason="candidate_signals_detected",
            emitted_count=len(records),
            candidate_ids=tuple(record.candidate_id for record in records),
            candidate_types=tuple(record.candidate_type for record in records),
        )

    def _build_requests(self, review_input: PostRunReviewInput) -> list[PostRunReviewCandidateCreate]:
        requests: list[PostRunReviewCandidateCreate] = []
        durable_request = self._build_durable_fact_request(review_input)
        if durable_request is not None:
            requests.append(durable_request)
        continuity_request = self._build_continuity_note_request(review_input)
        if continuity_request is not None:
            requests.append(continuity_request)
        return requests

    def _build_durable_fact_request(
        self,
        review_input: PostRunReviewInput,
    ) -> PostRunReviewCandidateCreate | None:
        signal_text = self._extract_first_signal(review_input.input_text, _DURABLE_FACT_PATTERNS)
        if signal_text is None:
            signal_text = self._extract_first_signal(review_input.response_text, _DURABLE_FACT_PATTERNS)
        if signal_text is None:
            return None

        fact_category = self._classify_fact_category(signal_text)
        return PostRunReviewCandidateCreate(
            agent_id=review_input.agent_id,
            run_id=review_input.run_id,
            trace_id=review_input.trace_id,
            candidate_type="durable_fact",
            summary=self._summarize("Review possible durable fact", signal_text),
            rationale="The completed run included explicit preference or constraint language worth governed review.",
            evidence_refs=self._build_evidence_refs(review_input),
            target_surface="project_memory",
            confidence=0.7,
            source_message_count=review_input.source_message_count,
            source_tool_result_count=review_input.source_tool_result_count,
            detail_payload=DurableFactCandidatePayload(
                suggested_destination="MEMORY.md",
                fact_category=fact_category,
                promotion_risk="low" if fact_category == "operator_preference" else "medium",
            ),
        )

    def _build_continuity_note_request(
        self,
        review_input: PostRunReviewInput,
    ) -> PostRunReviewCandidateCreate | None:
        signal_text = self._extract_first_signal(review_input.response_text, _FOLLOW_UP_PATTERNS)
        if signal_text is None:
            signal_text = self._extract_first_signal(review_input.input_text, _FOLLOW_UP_PATTERNS)
        if signal_text is None:
            return None

        return PostRunReviewCandidateCreate(
            agent_id=review_input.agent_id,
            run_id=review_input.run_id,
            trace_id=review_input.trace_id,
            candidate_type="continuity_note",
            summary=self._summarize("Keep follow-up continuity note", signal_text),
            rationale=(
                "The completed run left explicit follow-up work that should stay "
                "in runtime-managed continuity state."
            ),
            evidence_refs=self._build_evidence_refs(review_input),
            target_surface="session_continuity",
            confidence=0.64,
            source_message_count=review_input.source_message_count,
            source_tool_result_count=review_input.source_tool_result_count,
            detail_payload=ContinuityNoteCandidatePayload(note_class="follow_up"),
        )

    def _build_evidence_refs(self, review_input: PostRunReviewInput) -> tuple[ReviewEvidenceRef, ...]:
        refs = [
            ReviewEvidenceRef(
                ref_type="run_event",
                ref_id=f"{review_input.run_id}:input",
                label="input",
                excerpt=review_input.input_text[:160],
            ),
            ReviewEvidenceRef(
                ref_type="run_event",
                ref_id=f"{review_input.run_id}:response",
                label="response",
                excerpt=review_input.response_text[:160],
            ),
        ]
        refs.extend(
            ReviewEvidenceRef(
                ref_type="tool_artifact",
                ref_id=artifact_id,
                label="tool_artifact",
            )
            for artifact_id in review_input.tool_artifact_ids[:5]
        )
        return tuple(refs)

    @staticmethod
    def _extract_first_signal(source_text: str, patterns: tuple[re.Pattern[str], ...]) -> str | None:
        for line in _split_signal_lines(source_text):
            if any(pattern.search(line) for pattern in patterns):
                return line
        return None

    @staticmethod
    def _summarize(prefix: str, signal_text: str) -> str:
        normalized = signal_text.strip().replace("\n", " ")
        if len(normalized) > 180:
            normalized = f"{normalized[:177].rstrip()}..."
        return f"{prefix}: {normalized}"

    @staticmethod
    def _classify_fact_category(signal_text: str) -> str:
        lowered = signal_text.lower()
        if "prefer" in lowered:
            return "operator_preference"
        if "always" in lowered or "never" in lowered or "must" in lowered:
            return "operating_constraint"
        return "durable_fact"


def _split_signal_lines(source_text: str) -> list[str]:
    return [line.strip() for line in source_text.splitlines() if line.strip()]


class PostRunReviewLifecycleService:
    """Queue lifecycle helpers for stale visibility and bounded expiration."""

    def __init__(self, store: PostRunReviewCandidateStore) -> None:
        self._store = store

    async def summarize_queue(
        self,
        *,
        now: datetime | None = None,
        stale_after: timedelta = DEFAULT_STALE_AFTER,
    ) -> PostRunReviewQueueSummary:
        effective_now = now or _naive_utc_now()
        records = await self._store.list_candidates()
        grouped: dict[CandidateType, list[PostRunReviewCandidateRecord]] = {
            "durable_fact": [],
            "installed_skill_patch": [],
            "continuity_note": [],
        }
        for record in records:
            grouped[record.candidate_type].append(record)

        stats: list[PostRunReviewQueueTypeStats] = []
        total_pending = 0
        total_stale = 0
        total_expired = 0
        for candidate_type, items in grouped.items():
            pending_count = sum(1 for item in items if item.status == "pending")
            reviewed_count = sum(1 for item in items if item.status in {"approved", "rejected", "applied", "failed"})
            promoted_count = sum(1 for item in items if item.status in {"approved", "applied"})
            rejected_count = sum(1 for item in items if item.status == "rejected")
            failed_count = sum(1 for item in items if item.status == "failed")
            expired_count = sum(1 for item in items if item.status == "expired")
            stale_count = sum(
                1
                for item in items
                if item.status == "pending" and self._is_stale(item, now=effective_now, stale_after=stale_after)
            )
            promotion_rate = 0.0 if reviewed_count == 0 else round(promoted_count / reviewed_count, 3)
            stats.append(
                PostRunReviewQueueTypeStats(
                    candidate_type=candidate_type,
                    total_count=len(items),
                    pending_count=pending_count,
                    reviewed_count=reviewed_count,
                    promoted_count=promoted_count,
                    rejected_count=rejected_count,
                    failed_count=failed_count,
                    expired_count=expired_count,
                    stale_count=stale_count,
                    promotion_rate=promotion_rate,
                )
            )
            total_pending += pending_count
            total_stale += stale_count
            total_expired += expired_count

        return PostRunReviewQueueSummary(
            generated_at=effective_now,
            total_pending=total_pending,
            total_stale=total_stale,
            total_expired=total_expired,
            type_stats=tuple(stats),
        )

    async def expire_stale_candidates(
        self,
        *,
        now: datetime | None = None,
        limit: int | None = None,
    ) -> tuple[str, ...]:
        effective_now = now or _naive_utc_now()
        pending_candidates = await self._store.list_candidates(status="pending")
        expired_ids: list[str] = []
        for candidate in pending_candidates:
            if not self._is_expired(candidate, now=effective_now):
                continue
            await self._store.expire_candidate(candidate.candidate_id, expired_at=effective_now)
            expired_ids.append(candidate.candidate_id)
            if limit is not None and len(expired_ids) >= limit:
                break
        return tuple(expired_ids)

    @staticmethod
    def _is_stale(
        candidate: PostRunReviewCandidateRecord,
        *,
        now: datetime,
        stale_after: timedelta,
    ) -> bool:
        anchor = candidate.last_reviewed_at or candidate.created_at
        if candidate.expires_at is not None and candidate.expires_at <= now:
            return True
        return anchor <= now - stale_after

    @staticmethod
    def _is_expired(candidate: PostRunReviewCandidateRecord, *, now: datetime) -> bool:
        if candidate.expires_at is not None:
            return candidate.expires_at <= now
        return candidate.created_at + DEFAULT_CANDIDATE_TTL <= now


def _naive_utc_now() -> datetime:
    """Return the current UTC timestamp in the repo's naive DB format."""

    return datetime.now(UTC).replace(tzinfo=None)
