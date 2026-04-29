"""Typed resumable state for one HiveAgent run.

RunState is the durable, bounded resume contract for runtime governance. It is
separate from agent-level checkpoints: checkpoints keep recent conversation
continuity, while RunState captures per-run interruption, pending approvals, and
completed tool-call dedupe state.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal, Protocol, cast

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from hive.agent.scope import AgentScope
from hive.db.scoped import ScopedDB
from hive.errors import HiveError
from hive.governance.approval_results import ToolApprovalResult, ToolApprovalStatus, expired_tool_approval_result
from hive.security.memory_sanitizer import MemorySanitizer

MessageRole = Literal["system", "user", "assistant", "tool"]
type JsonScalar = str | int | float | bool | None
type JsonValue = JsonScalar | list["JsonValue"] | dict[str, "JsonValue"]

_MAX_MESSAGE_COUNT = 40
_MAX_MESSAGE_CONTENT_CHARS = 4_000
_MAX_INPUT_PREVIEW_CHARS = 500
_MAX_REASON_CHARS = 500
_MAX_ARGUMENT_JSON_CHARS = 8_000
_MAX_ARGUMENT_PREVIEW_CHARS = 1_000
_MAX_RESULT_PREVIEW_CHARS = 1_000
_MAX_SUMMARY_CHARS = 1_000
_MAX_POINTER_COUNT = 20
_MAX_POINTER_VALUE_CHARS = 500

_SANITIZER = MemorySanitizer()


def _utcnow() -> datetime:
    return datetime.now(UTC)


class RunStateError(HiveError):
    """Base error for run-state validation and persistence failures."""


class RunStatePayloadError(RunStateError):
    """Persisted run-state JSON failed typed validation."""


class RunResumeConflictError(RunStateError):
    """A duplicate resume decision conflicts with the previously recorded one."""


class RunStateStatus(StrEnum):
    RUNNING = "running"
    INTERRUPTED = "interrupted"
    AWAITING_APPROVAL = "awaiting_approval"
    COMPLETED = "completed"
    FAILED = "failed"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class RunResumeStatus(StrEnum):
    """Typed outcomes for store-level approval resume validation."""

    RESUMED = "resumed"
    ALREADY_RECORDED = "already_recorded"
    EXPIRED = "expired"
    NOT_FOUND = "not_found"
    TERMINAL = "terminal"
    MISMATCH = "mismatch"
    FAILED = "failed"


_TERMINAL_STATUSES = frozenset(
    {
        RunStateStatus.COMPLETED,
        RunStateStatus.FAILED,
        RunStateStatus.EXPIRED,
        RunStateStatus.CANCELLED,
    }
)


class RunResumeRequest(BaseModel):
    """Approval decision request for one pending tool call in a durable run."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    run_id: str
    approval_request_id: str
    tool_use_id: str
    approval_result: ToolApprovalResult
    actor_id: str | None = None
    audit_reason: str = ""
    requested_at: datetime = Field(default_factory=_utcnow)

    @field_validator("run_id", "approval_request_id", "tool_use_id")
    @classmethod
    def _non_empty_id(cls, value: str) -> str:
        if not value:
            raise ValueError("resume request identifiers must be non-empty")
        return value[:128]

    @field_validator("actor_id")
    @classmethod
    def _bound_actor_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _bounded_text(value, _MAX_POINTER_VALUE_CHARS)

    @field_validator("audit_reason")
    @classmethod
    def _bound_audit_reason(cls, value: str) -> str:
        return _bounded_text(value, _MAX_REASON_CHARS)

    @model_validator(mode="after")
    def _approval_result_matches_request(self) -> RunResumeRequest:
        if self.approval_result.approval_request_id != self.approval_request_id:
            raise ValueError("approval_result.approval_request_id must match the resume request")
        if self.approval_result.tool_use_id != self.tool_use_id:
            raise ValueError("approval_result.tool_use_id must match the resume request")
        return self


_ALLOWED_STATUS_TRANSITIONS: dict[RunStateStatus, frozenset[RunStateStatus]] = {
    RunStateStatus.RUNNING: frozenset(
        {
            RunStateStatus.INTERRUPTED,
            RunStateStatus.AWAITING_APPROVAL,
            RunStateStatus.COMPLETED,
            RunStateStatus.FAILED,
            RunStateStatus.EXPIRED,
            RunStateStatus.CANCELLED,
        }
    ),
    RunStateStatus.INTERRUPTED: frozenset(
        {
            RunStateStatus.RUNNING,
            RunStateStatus.AWAITING_APPROVAL,
            RunStateStatus.COMPLETED,
            RunStateStatus.FAILED,
            RunStateStatus.EXPIRED,
            RunStateStatus.CANCELLED,
        }
    ),
    RunStateStatus.AWAITING_APPROVAL: frozenset(
        {
            RunStateStatus.RUNNING,
            RunStateStatus.COMPLETED,
            RunStateStatus.FAILED,
            RunStateStatus.EXPIRED,
            RunStateStatus.CANCELLED,
        }
    ),
    RunStateStatus.COMPLETED: frozenset(),
    RunStateStatus.FAILED: frozenset(),
    RunStateStatus.EXPIRED: frozenset(),
    RunStateStatus.CANCELLED: frozenset(),
}


class ModelResponseSummary(BaseModel):
    """Bounded summary of the last model turn, never a raw provider payload."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    text_preview: str = ""
    stop_reason: str = ""
    tool_call_count: int = Field(default=0, ge=0)

    @field_validator("text_preview", "stop_reason")
    @classmethod
    def _bound_text(cls, value: str) -> str:
        return _bounded_text(value, _MAX_SUMMARY_CHARS)


class NormalizedToolCallSnapshot(BaseModel):
    """Bounded assistant tool-call snapshot for message replay context."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    tool_use_id: str
    tool_name: str
    arguments_preview: str = ""
    arguments_sha256: str = ""
    arguments_truncated: bool = False

    @field_validator("tool_use_id", "tool_name")
    @classmethod
    def _non_empty_id(cls, value: str) -> str:
        if not value:
            raise ValueError("tool call id and name must be non-empty")
        return value[:128]

    @field_validator("arguments_preview")
    @classmethod
    def _bound_arguments_preview(cls, value: str) -> str:
        return _bounded_text(value, _MAX_ARGUMENT_PREVIEW_CHARS)


class NormalizedMessageSnapshot(BaseModel):
    """Provider-neutral, bounded message snapshot for run resume."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    role: MessageRole
    content: str = ""
    tool_use_id: str | None = None
    tool_calls: tuple[NormalizedToolCallSnapshot, ...] = ()
    is_error: bool = False
    truncated: bool = False

    @field_validator("content")
    @classmethod
    def _bound_content(cls, value: str) -> str:
        return _bounded_text(value, _MAX_MESSAGE_CONTENT_CHARS)


class PendingToolCall(BaseModel):
    """Tool call that must be executed, approved, or skipped during resume."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    tool_use_id: str
    tool_name: str
    arguments: dict[str, JsonValue] = Field(default_factory=dict)
    arguments_preview: str = ""
    arguments_sha256: str = ""
    arguments_truncated: bool = False
    idempotency_key: str = ""
    approval_request_id: str | None = None

    @field_validator("tool_use_id", "tool_name")
    @classmethod
    def _non_empty_id(cls, value: str) -> str:
        if not value:
            raise ValueError("pending tool call id and name must be non-empty")
        return value[:128]

    @field_validator("arguments_preview")
    @classmethod
    def _bound_arguments_preview(cls, value: str) -> str:
        return _bounded_text(value, _MAX_ARGUMENT_PREVIEW_CHARS)


class PendingApprovalRef(BaseModel):
    """Pointer to an external governed approval surface."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    approval_request_id: str
    tool_use_id: str
    approval_surface: str
    reason: str = ""
    requested_at: datetime = Field(default_factory=_utcnow)
    expires_at: datetime | None = None

    @field_validator("approval_request_id", "tool_use_id", "approval_surface")
    @classmethod
    def _non_empty_ref(cls, value: str) -> str:
        if not value:
            raise ValueError("approval references must be non-empty")
        return value[:128]

    @field_validator("reason")
    @classmethod
    def _bound_reason(cls, value: str) -> str:
        return _bounded_text(value, _MAX_REASON_CHARS)


class CompletedToolCallRecord(BaseModel):
    """Bounded ledger record for a tool call that already completed."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    tool_use_id: str
    tool_name: str
    idempotency_key: str
    result_preview: str = ""
    is_error: bool = False
    completed_at: datetime = Field(default_factory=_utcnow)

    @field_validator("tool_use_id", "tool_name", "idempotency_key")
    @classmethod
    def _non_empty_value(cls, value: str) -> str:
        if not value:
            raise ValueError("completed tool-call identifiers must be non-empty")
        return value[:256]

    @field_validator("result_preview")
    @classmethod
    def _bound_result_preview(cls, value: str) -> str:
        return _bounded_text(value, _MAX_RESULT_PREVIEW_CHARS)


class RunState(BaseModel):
    """Durable state for one resumable agent run."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    project_id: str
    agent_id: str
    run_id: str
    trace_id: str = ""
    status: RunStateStatus = RunStateStatus.RUNNING
    original_input_preview: str = ""
    current_turn: int = Field(default=0, ge=0)
    messages: tuple[NormalizedMessageSnapshot, ...] = ()
    pending_tool_calls: tuple[PendingToolCall, ...] = ()
    pending_approvals: tuple[PendingApprovalRef, ...] = ()
    approval_results: tuple[ToolApprovalResult, ...] = ()
    completed_tool_call_ids: tuple[str, ...] = ()
    completed_tool_calls: tuple[CompletedToolCallRecord, ...] = ()
    last_model_response: ModelResponseSummary | None = None
    session_summary_version: int = Field(default=0, ge=0)
    workspace_resume_pointers: dict[str, str] = Field(default_factory=dict)
    event_sequence: int = Field(default=0, ge=0)
    created_at: datetime = Field(default_factory=_utcnow)
    updated_at: datetime = Field(default_factory=_utcnow)
    expires_at: datetime | None = None
    error_message: str | None = None

    @field_validator("project_id", "agent_id", "run_id")
    @classmethod
    def _non_empty_identity(cls, value: str) -> str:
        if not value:
            raise ValueError("run-state identity fields must be non-empty")
        return value[:128]

    @field_validator("original_input_preview")
    @classmethod
    def _bound_input(cls, value: str) -> str:
        return _bounded_text(value, _MAX_INPUT_PREVIEW_CHARS)

    @field_validator("error_message")
    @classmethod
    def _bound_error(cls, value: str | None) -> str | None:
        return None if value is None else _bounded_text(value, _MAX_REASON_CHARS)

    @field_validator("completed_tool_call_ids")
    @classmethod
    def _dedupe_completed_ids(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(dict.fromkeys(item[:128] for item in value if item))

    @field_validator("workspace_resume_pointers")
    @classmethod
    def _bound_workspace_pointers(cls, value: dict[str, str]) -> dict[str, str]:
        bounded: dict[str, str] = {}
        for key, raw in list(value.items())[:_MAX_POINTER_COUNT]:
            if not key:
                continue
            bounded[key[:64]] = _bounded_text(str(raw), _MAX_POINTER_VALUE_CHARS)
        return bounded

    def transition(self, status: RunStateStatus, *, error_message: str | None = None) -> RunState:
        """Return a copy with a validated status transition applied."""
        if self.status in _TERMINAL_STATUSES and status != self.status:
            raise RunStateError(f"Cannot transition terminal run state {self.status!s} to {status!s}.")
        if status != self.status and status not in _ALLOWED_STATUS_TRANSITIONS[self.status]:
            raise RunStateError(f"Invalid run-state transition {self.status!s} -> {status!s}.")
        bounded_error = None if error_message is None else _bounded_text(error_message, _MAX_REASON_CHARS)
        return self.model_copy(update={"status": status, "error_message": bounded_error, "updated_at": _utcnow()})

    def with_completed_tool_call(self, record: CompletedToolCallRecord) -> RunState:
        """Return a copy with one completed tool call added to the dedupe ledger."""
        existing = {item.tool_use_id: item for item in self.completed_tool_calls}
        existing[record.tool_use_id] = record
        completed_calls = tuple(existing.values())
        completed_ids = tuple(dict.fromkeys((*self.completed_tool_call_ids, record.tool_use_id)))
        return self.model_copy(
            update={
                "completed_tool_calls": completed_calls,
                "completed_tool_call_ids": completed_ids,
                "updated_at": _utcnow(),
            }
        )

    def with_runtime_snapshot(
        self,
        *,
        current_turn: int,
        messages: list[dict[str, object]],
        last_model_response: ModelResponseSummary | None = None,
    ) -> RunState:
        """Return a copy with bounded runtime replay context for the current turn."""
        return self.model_copy(
            update={
                "current_turn": current_turn,
                "messages": normalize_message_snapshot(messages),
                "last_model_response": last_model_response,
                "updated_at": _utcnow(),
            }
        )

    def with_approval_result(self, result: ToolApprovalResult) -> RunState:
        """Return a copy that records an approval result for runtime resume."""
        pending_approvals = tuple(
            approval
            for approval in self.pending_approvals
            if approval.approval_request_id != result.approval_request_id
        )
        pending_tool_calls = tuple(
            call
            for call in self.pending_tool_calls
            if call.approval_request_id != result.approval_request_id and call.tool_use_id != result.tool_use_id
        )
        next_status = RunStateStatus.AWAITING_APPROVAL if pending_approvals else RunStateStatus.RUNNING
        resumed = self.transition(next_status)
        updated_messages = resumed.messages
        if result.status is not ToolApprovalStatus.APPROVED:
            tool_message = result.to_tool_message()
            updated_messages = (*resumed.messages, *normalize_message_snapshot([tool_message]))
        return resumed.model_copy(
            update={
                "messages": updated_messages,
                "pending_approvals": pending_approvals,
                "pending_tool_calls": pending_tool_calls,
                "approval_results": (*resumed.approval_results, result),
                "updated_at": _utcnow(),
            }
        )

    def to_payload(self) -> dict[str, object]:
        """Serialize the typed state for JSONB persistence."""
        return cast(dict[str, object], self.model_dump(mode="json"))


class RunResumeResult(BaseModel):
    """Result of strict RunState approval resume validation."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    status: RunResumeStatus
    run_id: str
    message: str
    state: RunState | None = None
    pending_tool_call: PendingToolCall | None = None
    pending_approval: PendingApprovalRef | None = None
    approval_result: ToolApprovalResult | None = None


class _RunStateDB(Protocol):
    scope: AgentScope

    async def insert(self, table: str, **data: object) -> dict: ...

    async def query(self, table: str, **filters: object) -> list[dict]: ...

    async def update_one(self, table: str, row_id: object, **data: object) -> None: ...


class RunStateStore:
    """ScopedDB-backed persistence helper for RunState."""

    def __init__(self, db: ScopedDB, *, event_sequence_factory: Callable[[], int] | None = None) -> None:
        self._db: _RunStateDB = db
        self._event_sequence_factory = event_sequence_factory

    async def create(
        self,
        *,
        run_id: str,
        agent_id: str,
        trace_id: str,
        original_input: str,
        current_turn: int = 0,
        messages: list[dict[str, object]] | None = None,
        expires_at: datetime | None = None,
    ) -> RunState:
        state = RunState(
            project_id=_scope_project_id(self._db),
            agent_id=agent_id,
            run_id=run_id,
            trace_id=trace_id,
            original_input_preview=original_input,
            current_turn=current_turn,
            messages=normalize_message_snapshot(messages or []),
            expires_at=expires_at,
        )
        await self._db.insert(
            "agent_run_states",
            id=state.run_id,
            run_id=state.run_id,
            agent_id=state.agent_id,
            trace_id=state.trace_id,
            status=state.status.value,
            expires_at=state.expires_at,
            state_jsonb=state.to_payload(),
        )
        return await self._record_transition_event(state, "run_state_created")

    async def load(self, run_id: str) -> RunState | None:
        rows = await self._db.query("agent_run_states", run_id=run_id)
        if not rows:
            return None
        payload = rows[0].get("state_jsonb")
        if not isinstance(payload, dict):
            raise RunStatePayloadError(f"Run state {run_id!r} has malformed JSON payload.")
        try:
            return RunState.model_validate(payload)
        except ValidationError as exc:
            raise RunStatePayloadError(f"Run state {run_id!r} failed validation: {exc}") from exc

    async def resume_with_approval_result(
        self,
        request: RunResumeRequest,
        *,
        now: datetime | None = None,
    ) -> RunResumeResult:
        """Validate and record an approval decision against pending RunState refs.

        This store-level boundary does not execute tools or call the model. It
        records the model-visible approval result only after the decision is
        proven to match the pending approval/tool-call pair.
        """
        state = await self.load(request.run_id)
        if state is None:
            return RunResumeResult(
                status=RunResumeStatus.NOT_FOUND,
                run_id=request.run_id,
                message="run state was not found in the current scope",
            )

        duplicate = _find_approval_result(state, request.approval_request_id)
        if duplicate is not None:
            if _approval_results_equivalent(duplicate, request.approval_result):
                return RunResumeResult(
                    status=RunResumeStatus.ALREADY_RECORDED,
                    run_id=request.run_id,
                    message="approval decision was already recorded",
                    state=state,
                    approval_result=duplicate,
                )
            raise RunResumeConflictError(
                f"Approval request {request.approval_request_id!r} already has a different recorded decision."
            )

        if state.status in _TERMINAL_STATUSES:
            return RunResumeResult(
                status=RunResumeStatus.TERMINAL,
                run_id=request.run_id,
                message=f"terminal run state cannot resume: {state.status.value}",
                state=state,
            )

        if state.status not in {RunStateStatus.AWAITING_APPROVAL, RunStateStatus.INTERRUPTED}:
            return RunResumeResult(
                status=RunResumeStatus.FAILED,
                run_id=request.run_id,
                message=f"run state is not awaiting approval: {state.status.value}",
                state=state,
            )

        pending_approval = _find_pending_approval(state, request.approval_request_id)
        pending_call = _find_pending_tool_call(state, request.approval_request_id, request.tool_use_id)
        if (
            pending_approval is None
            or pending_call is None
            or pending_approval.tool_use_id != request.tool_use_id
            or pending_call.tool_use_id != pending_approval.tool_use_id
        ):
            return RunResumeResult(
                status=RunResumeStatus.MISMATCH,
                run_id=request.run_id,
                message="approval decision does not match a pending approval/tool-call pair",
                state=state,
                pending_tool_call=pending_call,
                pending_approval=pending_approval,
            )

        if request.approval_result.status is ToolApprovalStatus.APPROVED and pending_call.arguments_truncated:
            return RunResumeResult(
                status=RunResumeStatus.FAILED,
                run_id=request.run_id,
                message="approved tool call arguments are not safe to replay or execute",
                state=state,
                pending_tool_call=pending_call,
                pending_approval=pending_approval,
            )

        now = now or _utcnow()
        if pending_approval.expires_at is not None and pending_approval.expires_at <= now:
            expired_result = expired_tool_approval_result(
                tool_use_id=request.tool_use_id,
                approval_request_id=request.approval_request_id,
                audit_metadata={
                    "surface": pending_approval.approval_surface,
                    "expired_at": pending_approval.expires_at.isoformat(),
                },
            )
            updated = await self._claim_approval_result(state, expired_result, request=request)
            if updated is None:
                return await self._resolve_approval_claim_race(
                    request,
                    expected_result=expired_result,
                    duplicate_status=RunResumeStatus.EXPIRED,
                    duplicate_message="approval request expired before resume",
                )
            return RunResumeResult(
                status=RunResumeStatus.EXPIRED,
                run_id=request.run_id,
                message="approval request expired before resume",
                state=updated,
                pending_tool_call=pending_call,
                pending_approval=pending_approval,
                approval_result=expired_result,
            )

        updated = await self._claim_approval_result(state, request.approval_result, request=request)
        if updated is None:
            return await self._resolve_approval_claim_race(
                request,
                expected_result=request.approval_result,
                duplicate_status=RunResumeStatus.ALREADY_RECORDED,
                duplicate_message="approval decision was already recorded",
            )
        return RunResumeResult(
            status=RunResumeStatus.RESUMED,
            run_id=request.run_id,
            message="approval decision recorded for runtime resume",
            state=updated,
            pending_tool_call=pending_call,
            pending_approval=pending_approval,
            approval_result=request.approval_result,
        )

    async def update(self, state: RunState, *, event_type: str = "run_state_updated") -> RunState:
        updated = state.model_copy(update={"updated_at": _utcnow()})
        await self._persist(updated)
        return await self._record_transition_event(updated, event_type)

    async def mark_running(self, state: RunState) -> RunState:
        return await self.update(state.transition(RunStateStatus.RUNNING), event_type="run_state_resumed")

    async def interrupt(
        self,
        state: RunState,
        *,
        pending_tool_calls: tuple[PendingToolCall, ...] = (),
        pending_approvals: tuple[PendingApprovalRef, ...] = (),
        messages: tuple[NormalizedMessageSnapshot, ...] | None = None,
        awaiting_approval: bool = False,
    ) -> RunState:
        status = (
            RunStateStatus.AWAITING_APPROVAL if awaiting_approval or pending_approvals else RunStateStatus.INTERRUPTED
        )
        interrupted = state.model_copy(
            update={
                "status": status,
                "pending_tool_calls": pending_tool_calls,
                "pending_approvals": pending_approvals,
                "messages": messages if messages is not None else state.messages,
                "updated_at": _utcnow(),
            }
        )
        return await self.update(interrupted, event_type="run_state_interrupted")

    async def complete(self, state: RunState) -> RunState:
        return await self.update(state.transition(RunStateStatus.COMPLETED), event_type="run_state_completed")

    async def fail(self, state: RunState, *, error_message: str) -> RunState:
        return await self.update(
            state.transition(RunStateStatus.FAILED, error_message=error_message),
            event_type="run_state_failed",
        )

    async def expire(self, state: RunState, *, reason: str = "expired") -> RunState:
        return await self.update(
            state.transition(RunStateStatus.EXPIRED, error_message=reason),
            event_type="run_state_expired",
        )

    async def add_completed_tool_call(self, state: RunState, record: CompletedToolCallRecord) -> RunState:
        return await self.update(
            state.with_completed_tool_call(record),
            event_type="run_state_completed_tool_call_recorded",
        )

    async def record_runtime_snapshot(
        self,
        state: RunState,
        *,
        current_turn: int,
        messages: list[dict[str, object]],
        last_model_response: ModelResponseSummary | None = None,
    ) -> RunState:
        return await self.update(
            state.with_runtime_snapshot(
                current_turn=current_turn,
                messages=messages,
                last_model_response=last_model_response,
            ),
            event_type="run_state_snapshot_recorded",
        )

    async def record_approval_result(self, state: RunState, result: ToolApprovalResult) -> RunState:
        return await self.update(
            state.with_approval_result(result),
            event_type="run_state_approval_result_recorded",
        )

    async def _claim_approval_result(
        self,
        state: RunState,
        result: ToolApprovalResult,
        *,
        request: RunResumeRequest,
    ) -> RunState | None:
        """Atomically claim one pending approval before runtime side effects.

        Separate runtime processes do not share HiveAgent's in-memory resume
        lock, so approval resume must win a scoped database compare-and-set
        before the caller is allowed to continue into tool execution.
        """
        updated = state.with_approval_result(result)
        claim_data = {
            "status": updated.status.value,
            "trace_id": updated.trace_id,
            "agent_id": updated.agent_id,
            "expires_at": updated.expires_at,
            "state_jsonb": updated.to_payload(),
        }
        claimed = await self._compare_and_update_run_state(
            state.run_id,
            expected={"status": state.status.value, "state_jsonb": state.to_payload()},
            data=claim_data,
        )
        if not claimed:
            return None
        await self._db.update_one("agent_runs", state.run_id, status=updated.status.value)
        return await self._record_transition_event(updated, "run_state_approval_result_recorded")

    async def _resolve_approval_claim_race(
        self,
        request: RunResumeRequest,
        *,
        expected_result: ToolApprovalResult,
        duplicate_status: RunResumeStatus,
        duplicate_message: str,
    ) -> RunResumeResult:
        """Reload state after a lost approval claim and return an idempotent result."""
        state = await self.load(request.run_id)
        if state is None:
            return RunResumeResult(
                status=RunResumeStatus.NOT_FOUND,
                run_id=request.run_id,
                message="run state was not found in the current scope",
            )

        duplicate = _find_approval_result(state, request.approval_request_id)
        if duplicate is not None:
            if _approval_results_equivalent(duplicate, expected_result):
                return RunResumeResult(
                    status=duplicate_status,
                    run_id=request.run_id,
                    message=duplicate_message,
                    state=state,
                    approval_result=duplicate,
                )
            raise RunResumeConflictError(
                f"Approval request {request.approval_request_id!r} already has a different recorded decision."
            )

        if state.status in _TERMINAL_STATUSES:
            return RunResumeResult(
                status=RunResumeStatus.TERMINAL,
                run_id=request.run_id,
                message=f"terminal run state cannot resume: {state.status.value}",
                state=state,
            )

        return RunResumeResult(
            status=RunResumeStatus.FAILED,
            run_id=request.run_id,
            message="run state changed before approval decision could be recorded",
            state=state,
        )

    async def _compare_and_update_run_state(
        self,
        run_id: str,
        *,
        expected: dict[str, object],
        data: dict[str, object],
    ) -> bool:
        compare_and_update = getattr(self._db, "compare_and_update_one", None)
        if compare_and_update is None:
            await self._db.update_one("agent_run_states", run_id, **data)
            return True
        return bool(
            await compare_and_update(
                "agent_run_states",
                run_id,
                expected=expected,
                data=data,
            )
        )

    async def _persist(self, state: RunState) -> None:
        await self._db.update_one(
            "agent_run_states",
            state.run_id,
            status=state.status.value,
            trace_id=state.trace_id,
            agent_id=state.agent_id,
            expires_at=state.expires_at,
            state_jsonb=state.to_payload(),
        )
        await self._db.update_one("agent_runs", state.run_id, status=state.status.value)

    async def _record_transition_event(self, state: RunState, event_type: str) -> RunState:
        event_sequence = (
            self._event_sequence_factory() if self._event_sequence_factory is not None else state.event_sequence + 1
        )
        payload = {
            "status": state.status.value,
            "pending_tool_call_count": len(state.pending_tool_calls),
            "pending_approval_count": len(state.pending_approvals),
            "completed_tool_call_count": len(state.completed_tool_call_ids),
        }
        await self._db.insert(
            "agent_run_events",
            run_id=state.run_id,
            trace_id=state.trace_id,
            agent_id=state.agent_id,
            sequence_no=event_sequence,
            category="run",
            event_type=event_type,
            payload=payload,
        )
        advanced = state.model_copy(update={"event_sequence": event_sequence, "updated_at": _utcnow()})
        await self._db.update_one(
            "agent_run_states",
            state.run_id,
            status=advanced.status.value,
            trace_id=advanced.trace_id,
            agent_id=advanced.agent_id,
            expires_at=advanced.expires_at,
            state_jsonb=advanced.to_payload(),
        )
        return advanced


def normalize_message_snapshot(messages: list[dict[str, object]]) -> tuple[NormalizedMessageSnapshot, ...]:
    """Normalize arbitrary runtime messages into bounded RunState snapshots."""
    normalized: list[NormalizedMessageSnapshot] = []
    for message in messages[-_MAX_MESSAGE_COUNT:]:
        raw_role = message.get("role")
        if raw_role not in {"system", "user", "assistant", "tool"}:
            raise RunStatePayloadError(f"Unsupported message role in run state: {raw_role!r}")
        role = cast(MessageRole, raw_role)
        content = _stringify_content(message.get("content", ""))
        bounded_content = _bounded_text(content, _MAX_MESSAGE_CONTENT_CHARS)
        normalized.append(
            NormalizedMessageSnapshot(
                role=role,
                content=bounded_content,
                tool_use_id=_optional_string(message.get("tool_use_id") or message.get("tool_call_id")),
                tool_calls=_normalize_tool_calls(message.get("tool_calls")),
                is_error=bool(message.get("is_error", False)),
                truncated=len(_SANITIZER.sanitize(content)) > _MAX_MESSAGE_CONTENT_CHARS,
            )
        )
    return tuple(normalized)


def build_pending_tool_call(
    *,
    run_id: str,
    turn: int,
    tool_use_id: str,
    tool_name: str,
    arguments: dict[str, JsonValue],
    approval_request_id: str | None = None,
) -> PendingToolCall:
    """Build a bounded pending tool-call record with a stable idempotency key."""
    bounded_args, truncated = _bounded_json_object(arguments, max_chars=_MAX_ARGUMENT_JSON_CHARS)
    args_json = _canonical_json(bounded_args)
    args_hash = hashlib.sha256(args_json.encode("utf-8")).hexdigest()
    idempotency_source = f"{run_id}:{turn}:{tool_use_id}:{tool_name}:{args_hash}"
    return PendingToolCall(
        tool_use_id=tool_use_id,
        tool_name=tool_name,
        arguments=bounded_args,
        arguments_preview=_bounded_text(args_json, _MAX_ARGUMENT_PREVIEW_CHARS),
        arguments_sha256=args_hash,
        arguments_truncated=truncated,
        idempotency_key=hashlib.sha256(idempotency_source.encode("utf-8")).hexdigest(),
        approval_request_id=approval_request_id,
    )


def build_completed_tool_call_record(
    *,
    pending_call: PendingToolCall,
    result_content: str,
    is_error: bool = False,
) -> CompletedToolCallRecord:
    """Build a bounded completed-call ledger record from a pending call."""
    return CompletedToolCallRecord(
        tool_use_id=pending_call.tool_use_id,
        tool_name=pending_call.tool_name,
        idempotency_key=pending_call.idempotency_key,
        result_preview=result_content,
        is_error=is_error,
    )


def _normalize_tool_calls(raw_tool_calls: object) -> tuple[NormalizedToolCallSnapshot, ...]:
    if raw_tool_calls is None:
        return ()
    if not isinstance(raw_tool_calls, list):
        raise RunStatePayloadError("message tool_calls must be a list")
    snapshots: list[NormalizedToolCallSnapshot] = []
    for raw_call in raw_tool_calls:
        if not isinstance(raw_call, dict):
            raise RunStatePayloadError("tool call entries must be objects")
        function = raw_call.get("function")
        function_obj = function if isinstance(function, dict) else {}
        arguments = function_obj.get("arguments", raw_call.get("arguments", {}))
        if isinstance(arguments, str):
            try:
                parsed_arguments = json.loads(arguments)
            except json.JSONDecodeError:
                parsed_arguments = {"_unparsed_arguments": arguments}
        else:
            parsed_arguments = arguments
        bounded_args, truncated = _bounded_json_object(parsed_arguments, max_chars=_MAX_ARGUMENT_JSON_CHARS)
        args_json = _canonical_json(bounded_args)
        snapshots.append(
            NormalizedToolCallSnapshot(
                tool_use_id=str(raw_call.get("id") or raw_call.get("tool_use_id") or uuid.uuid4().hex),
                tool_name=str(function_obj.get("name") or raw_call.get("name") or "unknown"),
                arguments_preview=args_json,
                arguments_sha256=hashlib.sha256(args_json.encode("utf-8")).hexdigest(),
                arguments_truncated=truncated,
            )
        )
    return tuple(snapshots)


def _bounded_json_object(value: object, *, max_chars: int) -> tuple[dict[str, JsonValue], bool]:
    if not isinstance(value, dict):
        return {}, True
    try:
        original_canonical = _canonical_json(value)
    except TypeError:
        original_canonical = None
    sanitized = _sanitize_json_value(value)
    if not isinstance(sanitized, dict):
        return {}, True
    canonical = _canonical_json(sanitized)
    if len(canonical) <= max_chars:
        return sanitized, original_canonical is None or canonical != original_canonical
    preview = _bounded_text(canonical, _MAX_ARGUMENT_PREVIEW_CHARS)
    return {"_truncated_arguments_preview": preview}, True


def _sanitize_json_value(value: object) -> JsonValue:
    if value is None or isinstance(value, bool | int | float):
        return value
    if isinstance(value, str):
        return _bounded_text(value, _MAX_ARGUMENT_PREVIEW_CHARS)
    if isinstance(value, list):
        return [_sanitize_json_value(item) for item in value[:50]]
    if isinstance(value, dict):
        result: dict[str, JsonValue] = {}
        for key, item in list(value.items())[:100]:
            result[str(key)[:128]] = _sanitize_json_value(item)
        return result
    return _bounded_text(str(value), _MAX_ARGUMENT_PREVIEW_CHARS)


def _canonical_json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _bounded_text(value: str, max_chars: int) -> str:
    sanitized = _SANITIZER.sanitize(str(value))
    if len(sanitized) <= max_chars:
        return sanitized
    omitted = len(sanitized) - max_chars
    suffix = f"...[omitted {omitted} chars]"
    keep = max(max_chars - len(suffix), 0)
    return sanitized[:keep] + suffix


def _stringify_content(value: object) -> str:
    if isinstance(value, str):
        return value
    if value is None:
        return ""
    return _canonical_json(value)


def _optional_string(value: object) -> str | None:
    if value is None:
        return None
    text = str(value)
    return text[:128] if text else None


def _find_pending_approval(state: RunState, approval_request_id: str) -> PendingApprovalRef | None:
    for approval in state.pending_approvals:
        if approval.approval_request_id == approval_request_id:
            return approval
    return None


def _find_pending_tool_call(
    state: RunState,
    approval_request_id: str,
    tool_use_id: str,
) -> PendingToolCall | None:
    for call in state.pending_tool_calls:
        if call.tool_use_id != tool_use_id:
            continue
        if call.approval_request_id not in {None, approval_request_id}:
            continue
        return call
    return None


def _find_approval_result(state: RunState, approval_request_id: str) -> ToolApprovalResult | None:
    for result in state.approval_results:
        if result.approval_request_id == approval_request_id:
            return result
    return None


def _approval_results_equivalent(left: ToolApprovalResult, right: ToolApprovalResult) -> bool:
    comparable_fields = (
        "tool_use_id",
        "approval_request_id",
        "status",
        "model_visible_message",
        "reason",
        "audit_metadata",
    )
    return all(getattr(left, field) == getattr(right, field) for field in comparable_fields)


def _scope_project_id(db: _RunStateDB) -> str:
    project_id = getattr(db.scope, "project_id", None)
    if not isinstance(project_id, str) or not project_id:
        raise RunStateError("RunStateStore requires a ScopedDB with a project_id scope.")
    return project_id


__all__ = [
    "CompletedToolCallRecord",
    "ModelResponseSummary",
    "NormalizedMessageSnapshot",
    "NormalizedToolCallSnapshot",
    "PendingApprovalRef",
    "PendingToolCall",
    "RunState",
    "RunStateError",
    "RunStatePayloadError",
    "RunResumeConflictError",
    "RunResumeRequest",
    "RunResumeResult",
    "RunResumeStatus",
    "RunStateStatus",
    "RunStateStore",
    "build_completed_tool_call_record",
    "build_pending_tool_call",
    "normalize_message_snapshot",
]
