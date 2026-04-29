"""Conservative orchestration primitives for ToolRegistry."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal, Protocol

from hive.agent.providers.base import ToolCall
from hive.agent.scope import AgentScope
from hive.agent.tools.base import Tool
from hive.capabilities import resolve_tool_capability_specs
from hive.security.memory_sanitizer import MemorySanitizer

BatchMode = Literal["concurrent", "exclusive"]
ProgressStage = Literal["queued", "running", "completed", "failed"]
ApprovalPolicy = Literal["none", "operator_required"]

_ARGUMENT_PREVIEW_CHARS = 1_000
_DECISION_REASON_CHARS = 500
_SANITIZER = MemorySanitizer()


class ToolArtifactClass(StrEnum):
    TEXT_BLOB = "text_blob"
    SEARCH_RESULT = "search_result"
    FILE_READ = "file_read"
    STRUCTURED_QUERY = "structured_query"
    ERROR = "error"


class PlannedToolStatus(StrEnum):
    READY = "ready"
    REQUIRES_APPROVAL = "requires_approval"
    BLOCKED = "blocked"
    COMPLETED = "completed"
    SKIPPED_DUPLICATE = "skipped_duplicate"
    FAILED = "failed"
    REJECTED = "rejected"


class _ToolValidator(Protocol):
    def validate(self, scope: AgentScope, tool_name: str, arguments: dict) -> tuple[bool, str]: ...


@dataclass(slots=True)
class ToolProgressEvent:
    tool_use_id: str
    tool_name: str
    stage: ProgressStage
    message: str | None = None
    metadata: dict[str, object] = field(default_factory=dict)


@dataclass(slots=True)
class ToolExecutionEnvelope:
    tool_use_id: str
    tool_name: str
    content: str
    is_error: bool = False
    artifact_class: ToolArtifactClass = ToolArtifactClass.TEXT_BLOB
    raw_size_chars: int = 0
    compacted: bool = False
    metadata: dict[str, str | int | float | bool] = field(default_factory=dict)

    def to_message(self) -> dict[str, object]:
        message: dict[str, object] = {
            "role": "tool",
            "tool_use_id": self.tool_use_id,
            "content": self.content,
        }
        if self.is_error:
            message["is_error"] = True
        return message


@dataclass(frozen=True, slots=True)
class ToolApprovalRequest:
    tool_use_id: str
    tool_name: str
    approval_policy: ApprovalPolicy
    reason: str
    capability_ids: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ToolExecutionDecision:
    status: PlannedToolStatus
    reason: str = ""
    model_visible_message: str = ""


@dataclass(frozen=True, slots=True)
class PlannedToolCall:
    run_id: str
    turn: int
    tool_use_id: str
    tool_name: str
    capability_ids: tuple[str, ...]
    arguments_preview: str
    arguments_sha256: str
    idempotency_key: str
    decision: ToolExecutionDecision
    requires_approval: bool = False
    approval_policy: ApprovalPolicy = "none"
    approval_request: ToolApprovalRequest | None = None

    @property
    def resume_status(self) -> str:
        return self.decision.status.value


@dataclass(frozen=True, slots=True)
class ToolExecutionPlan:
    run_id: str
    turn: int
    calls: tuple[PlannedToolCall, ...]
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @property
    def ready_calls(self) -> tuple[PlannedToolCall, ...]:
        return tuple(call for call in self.calls if call.decision.status == PlannedToolStatus.READY)

    @property
    def blocked_calls(self) -> tuple[PlannedToolCall, ...]:
        return tuple(
            call
            for call in self.calls
            if call.decision.status in {PlannedToolStatus.BLOCKED, PlannedToolStatus.REJECTED}
        )

    @property
    def approval_required_calls(self) -> tuple[PlannedToolCall, ...]:
        return tuple(call for call in self.calls if call.decision.status == PlannedToolStatus.REQUIRES_APPROVAL)

    @property
    def duplicate_calls(self) -> tuple[PlannedToolCall, ...]:
        return tuple(call for call in self.calls if call.decision.status == PlannedToolStatus.SKIPPED_DUPLICATE)

    def to_summary(self) -> dict[str, object]:
        return {
            "run_id": self.run_id,
            "turn": self.turn,
            "tool_call_count": len(self.calls),
            "ready_count": len(self.ready_calls),
            "blocked_count": len(self.blocked_calls),
            "approval_required_count": len(self.approval_required_calls),
            "duplicate_count": len(self.duplicate_calls),
            "statuses": [call.decision.status.value for call in self.calls],
        }


@dataclass(slots=True)
class PreparedToolCall:
    call: ToolCall
    tool: Tool


@dataclass(slots=True)
class ToolExecutionBatch:
    mode: BatchMode
    calls: list[PreparedToolCall]


def build_tool_execution_plan(
    *,
    run_id: str,
    turn: int,
    tool_calls: list[ToolCall],
    available_tools: Mapping[str, object],
    scope: AgentScope,
    validator: _ToolValidator,
    blocked_tool_reasons: Mapping[str, str] | None = None,
    completed_tool_call_ids: set[str] | frozenset[str] | None = None,
    approval_required_tool_names: set[str] | frozenset[str] | None = None,
    run_validator: bool = True,
) -> ToolExecutionPlan:
    """Plan tool calls before side effects, preserving bounded audit metadata."""
    blocked_reasons = blocked_tool_reasons or {}
    completed_ids = completed_tool_call_ids or frozenset()
    approval_required_names = approval_required_tool_names or frozenset()
    planned_calls: list[PlannedToolCall] = []

    for call in tool_calls:
        arguments_preview, arguments_sha256 = _summarize_arguments(call.arguments)
        capability_ids = tuple(spec.id for spec in resolve_tool_capability_specs(call.name))
        idempotency_key = _tool_idempotency_key(
            run_id=run_id,
            turn=turn,
            tool_use_id=call.id,
            tool_name=call.name,
            arguments_sha256=arguments_sha256,
        )
        decision = _plan_tool_decision(
            call=call,
            available_tools=available_tools,
            scope=scope,
            validator=validator,
            blocked_tool_reasons=blocked_reasons,
            completed_tool_call_ids=completed_ids,
            approval_required_tool_names=approval_required_names,
            run_validator=run_validator,
        )
        approval_request = None
        approval_policy: ApprovalPolicy = "none"
        requires_approval = decision.status == PlannedToolStatus.REQUIRES_APPROVAL
        if requires_approval:
            approval_policy = "operator_required"
            approval_request = ToolApprovalRequest(
                tool_use_id=call.id,
                tool_name=call.name,
                approval_policy=approval_policy,
                reason=decision.reason,
                capability_ids=capability_ids,
            )
        planned_calls.append(
            PlannedToolCall(
                run_id=run_id,
                turn=turn,
                tool_use_id=call.id,
                tool_name=call.name,
                capability_ids=capability_ids,
                arguments_preview=arguments_preview,
                arguments_sha256=arguments_sha256,
                idempotency_key=idempotency_key,
                decision=decision,
                requires_approval=requires_approval,
                approval_policy=approval_policy,
                approval_request=approval_request,
            )
        )

    return ToolExecutionPlan(run_id=run_id, turn=turn, calls=tuple(planned_calls))


def _plan_tool_decision(
    *,
    call: ToolCall,
    available_tools: Mapping[str, object],
    scope: AgentScope,
    validator: _ToolValidator,
    blocked_tool_reasons: Mapping[str, str],
    completed_tool_call_ids: set[str] | frozenset[str],
    approval_required_tool_names: set[str] | frozenset[str],
    run_validator: bool,
) -> ToolExecutionDecision:
    if call.id in completed_tool_call_ids:
        return ToolExecutionDecision(
            status=PlannedToolStatus.SKIPPED_DUPLICATE,
            reason="tool call already completed for this run",
            model_visible_message="This tool call was already completed earlier in the run and was not repeated.",
        )
    blocked_reason = blocked_tool_reasons.get(call.name)
    if blocked_reason is not None:
        return ToolExecutionDecision(
            status=PlannedToolStatus.BLOCKED,
            reason=_bounded_text(blocked_reason, _DECISION_REASON_CHARS),
            model_visible_message=f"Blocked: {_bounded_text(blocked_reason, _DECISION_REASON_CHARS)}",
        )
    if call.name not in available_tools:
        return ToolExecutionDecision(
            status=PlannedToolStatus.REJECTED,
            reason=f"Unknown tool: {call.name}",
            model_visible_message=f"Unknown tool: {call.name}",
        )
    if run_validator:
        allowed, reject_reason = validator.validate(scope, call.name, call.arguments)
        if not allowed:
            reason = _bounded_text(reject_reason, _DECISION_REASON_CHARS)
            return ToolExecutionDecision(
                status=PlannedToolStatus.BLOCKED,
                reason=reason,
                model_visible_message=f"Blocked: {reason}",
            )
    if call.name in approval_required_tool_names:
        return ToolExecutionDecision(
            status=PlannedToolStatus.REQUIRES_APPROVAL,
            reason="operator approval required by policy",
            model_visible_message="This tool call is waiting for operator approval before execution.",
        )
    return ToolExecutionDecision(status=PlannedToolStatus.READY)


def tool_is_concurrency_safe(tool: Tool | object, arguments: dict) -> bool:
    checker = getattr(type(tool), "is_concurrency_safe", None)
    if callable(checker):
        return bool(checker(arguments))
    checker = getattr(tool, "is_concurrency_safe", None)
    if callable(checker):
        return bool(checker(arguments))
    return False


def tool_interrupt_behavior(tool: Tool | object) -> str:
    getter = getattr(type(tool), "interrupt_behavior", None)
    if callable(getter):
        return str(getter())
    getter = getattr(tool, "interrupt_behavior", None)
    if callable(getter):
        return str(getter())
    return "block"


def partition_tool_calls(
    prepared_calls: list[PreparedToolCall],
) -> list[ToolExecutionBatch]:
    """Partition calls into contiguous concurrent-safe and exclusive batches."""
    batches: list[ToolExecutionBatch] = []
    concurrent_buffer: list[PreparedToolCall] = []

    for prepared in prepared_calls:
        if tool_is_concurrency_safe(prepared.tool, prepared.call.arguments):
            concurrent_buffer.append(prepared)
            continue

        if concurrent_buffer:
            batches.append(ToolExecutionBatch(mode="concurrent", calls=concurrent_buffer))
            concurrent_buffer = []
        batches.append(ToolExecutionBatch(mode="exclusive", calls=[prepared]))

    if concurrent_buffer:
        batches.append(ToolExecutionBatch(mode="concurrent", calls=concurrent_buffer))

    return batches


def classify_tool_artifact(tool_name: str, content: str, *, is_error: bool = False) -> ToolArtifactClass:
    """Assign a conservative artifact class for tool-output retention policy."""
    if is_error:
        return ToolArtifactClass.ERROR

    lowered_tool_name = tool_name.lower()
    lowered_content = content.lower()
    if any(marker in lowered_tool_name for marker in ("read", "open_file", "cat_file", "view_file")):
        return ToolArtifactClass.FILE_READ
    if any(marker in lowered_tool_name for marker in ("search", "grep", "rg", "find")):
        return ToolArtifactClass.SEARCH_RESULT
    if any(marker in lowered_tool_name for marker in ("query", "sql", "metrics", "list_")):
        return ToolArtifactClass.STRUCTURED_QUERY
    if "http://" in lowered_content or "https://" in lowered_content:
        return ToolArtifactClass.SEARCH_RESULT
    return ToolArtifactClass.TEXT_BLOB


def _tool_idempotency_key(
    *,
    run_id: str,
    turn: int,
    tool_use_id: str,
    tool_name: str,
    arguments_sha256: str,
) -> str:
    source = f"{run_id}:{turn}:{tool_use_id}:{tool_name}:{arguments_sha256}"
    return hashlib.sha256(source.encode("utf-8")).hexdigest()


def _summarize_arguments(arguments: dict) -> tuple[str, str]:
    canonical = json.dumps(arguments, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    sanitized = _bounded_text(canonical, _ARGUMENT_PREVIEW_CHARS)
    return sanitized, hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _bounded_text(value: str, max_chars: int) -> str:
    sanitized = _SANITIZER.sanitize(str(value))
    if len(sanitized) <= max_chars:
        return sanitized
    omitted = len(sanitized) - max_chars
    suffix = f"...[omitted {omitted} chars]"
    keep = max(max_chars - len(suffix), 0)
    return sanitized[:keep] + suffix
