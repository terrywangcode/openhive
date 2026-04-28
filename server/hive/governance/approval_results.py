"""Provider-neutral approval result messages for resumable tool calls."""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from hive.security.memory_sanitizer import MemorySanitizer

_APPROVAL_TEXT_CHARS = 800
_AUDIT_VALUE_CHARS = 500
_SANITIZER = MemorySanitizer()


type ReviewStatus = Literal["rejected", "applied", "failed", "noop"]
type CandidateStatus = Literal["applied", "rejected", "failed", "noop"]


class ToolApprovalStatus(StrEnum):
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    REQUIRES_MORE_CONTEXT = "requires_more_context"
    SUPERSEDED = "superseded"
    FAILED = "failed"


class ToolApprovalResult(BaseModel):
    """Bounded approval outcome that can be appended as a tool message."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    tool_use_id: str
    approval_request_id: str
    status: ToolApprovalStatus
    model_visible_message: str
    reason: str = ""
    audit_metadata: dict[str, str] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @field_validator("tool_use_id", "approval_request_id")
    @classmethod
    def _non_empty_id(cls, value: str) -> str:
        if not value:
            raise ValueError("approval result identifiers must be non-empty")
        return value[:128]

    @field_validator("model_visible_message", "reason")
    @classmethod
    def _bound_visible_text(cls, value: str) -> str:
        return _bounded_text(value, _APPROVAL_TEXT_CHARS)

    @field_validator("audit_metadata")
    @classmethod
    def _bound_audit_metadata(cls, value: dict[str, str]) -> dict[str, str]:
        bounded: dict[str, str] = {}
        for key, raw in list(value.items())[:20]:
            if not key:
                continue
            bounded[key[:64]] = _bounded_text(str(raw), _AUDIT_VALUE_CHARS)
        return bounded

    def to_tool_message(self) -> dict[str, object]:
        """Serialize as the provider-neutral OpenHive tool-result message shape."""
        payload = {
            "approval_status": self.status.value,
            "approval_request_id": self.approval_request_id,
            "message": self.model_visible_message,
        }
        if self.reason:
            payload["reason"] = self.reason
        message: dict[str, object] = {
            "role": "tool",
            "tool_use_id": self.tool_use_id,
            "content": json.dumps(payload, ensure_ascii=False, sort_keys=True),
        }
        if self.status is ToolApprovalStatus.FAILED:
            message["is_error"] = True
        return message


def rejected_tool_approval_result(
    *,
    tool_use_id: str,
    approval_request_id: str,
    model_visible_message: str = "The operator rejected this tool call. Replan with a safer alternative.",
    operator_comment: str | None = None,
    audit_metadata: Mapping[str, str] | None = None,
) -> ToolApprovalResult:
    """Build a rejection result without leaking operator-only comments to the model."""
    metadata = dict(audit_metadata or {})
    if operator_comment:
        metadata["operator_comment"] = operator_comment
    return ToolApprovalResult(
        tool_use_id=tool_use_id,
        approval_request_id=approval_request_id,
        status=ToolApprovalStatus.REJECTED,
        model_visible_message=model_visible_message,
        reason="operator_rejected",
        audit_metadata=metadata,
    )


def expired_tool_approval_result(
    *,
    tool_use_id: str,
    approval_request_id: str,
    model_visible_message: str = "The approval request expired. Replan without repeating the blocked side effect.",
    audit_metadata: Mapping[str, str] | None = None,
) -> ToolApprovalResult:
    return ToolApprovalResult(
        tool_use_id=tool_use_id,
        approval_request_id=approval_request_id,
        status=ToolApprovalStatus.EXPIRED,
        model_visible_message=model_visible_message,
        reason="approval_expired",
        audit_metadata=dict(audit_metadata or {}),
    )


def approval_result_from_change_review(
    *,
    tool_use_id: str,
    approval_request_id: str,
    change_id: int,
    status: ReviewStatus,
    message: str,
    commit_hash: str | None = None,
) -> ToolApprovalResult:
    mapped_status = _map_review_status(status)
    return ToolApprovalResult(
        tool_use_id=tool_use_id,
        approval_request_id=approval_request_id,
        status=mapped_status,
        model_visible_message=_message_for_status(mapped_status),
        reason=f"change_review_{status}",
        audit_metadata={
            "surface": "governed_change",
            "change_id": str(change_id),
            "review_message": message,
            **({"commit_hash": commit_hash} if commit_hash else {}),
        },
    )


def approval_result_from_dev_task_decision(
    *,
    tool_use_id: str,
    approval_request_id: str,
    task_id: str,
    approved: bool,
    comment: str | None = None,
) -> ToolApprovalResult:
    status = ToolApprovalStatus.APPROVED if approved else ToolApprovalStatus.REJECTED
    return ToolApprovalResult(
        tool_use_id=tool_use_id,
        approval_request_id=approval_request_id,
        status=status,
        model_visible_message=_message_for_status(status),
        reason="dev_task_patch_approved" if approved else "dev_task_patch_rejected",
        audit_metadata={
            "surface": "dev_task_patch",
            "task_id": task_id,
            **({"operator_comment": comment} if comment else {}),
        },
    )


def approval_result_from_post_run_review(
    *,
    tool_use_id: str,
    approval_request_id: str,
    candidate_id: str,
    candidate_status: CandidateStatus,
    message: str,
) -> ToolApprovalResult:
    mapped_status = _map_review_status(candidate_status)
    return ToolApprovalResult(
        tool_use_id=tool_use_id,
        approval_request_id=approval_request_id,
        status=mapped_status,
        model_visible_message=_message_for_status(mapped_status),
        reason=f"post_run_review_{candidate_status}",
        audit_metadata={
            "surface": "post_run_review",
            "candidate_id": candidate_id,
            "review_message": message,
        },
    )


def _map_review_status(status: ReviewStatus | CandidateStatus) -> ToolApprovalStatus:
    if status == "applied":
        return ToolApprovalStatus.APPROVED
    if status == "rejected":
        return ToolApprovalStatus.REJECTED
    if status == "failed":
        return ToolApprovalStatus.FAILED
    return ToolApprovalStatus.SUPERSEDED


def _message_for_status(status: ToolApprovalStatus) -> str:
    if status is ToolApprovalStatus.APPROVED:
        return "The operator approved this tool call. Continue from the approved result."
    if status is ToolApprovalStatus.REJECTED:
        return "The operator rejected this tool call. Replan with a safer alternative."
    if status is ToolApprovalStatus.EXPIRED:
        return "The approval request expired. Replan without repeating the blocked side effect."
    if status is ToolApprovalStatus.SUPERSEDED:
        return "The approval request is no longer active. Refresh state before continuing."
    if status is ToolApprovalStatus.REQUIRES_MORE_CONTEXT:
        return "The operator requested more context before approving this tool call."
    return "The approval workflow failed. Do not repeat the side effect unless a new approval is requested."


def _bounded_text(value: str, max_chars: int) -> str:
    sanitized = _SANITIZER.sanitize(str(value))
    if len(sanitized) <= max_chars:
        return sanitized
    omitted = len(sanitized) - max_chars
    suffix = f"...[omitted {omitted} chars]"
    keep = max(max_chars - len(suffix), 0)
    return sanitized[:keep] + suffix


__all__ = [
    "ToolApprovalResult",
    "ToolApprovalStatus",
    "approval_result_from_change_review",
    "approval_result_from_dev_task_decision",
    "approval_result_from_post_run_review",
    "expired_tool_approval_result",
    "rejected_tool_approval_result",
]
