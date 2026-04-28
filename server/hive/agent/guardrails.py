"""Typed guardrail stage results for runtime governance."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator

from hive.security.memory_sanitizer import MemorySanitizer

_TEXT_LIMIT = 600
_METADATA_VALUE_LIMIT = 500
_SANITIZER = MemorySanitizer()


class GuardrailStage(StrEnum):
    INPUT = "input"
    TOOL_INPUT = "tool_input"
    TOOL_OUTPUT = "tool_output"
    RESPONSE_OUTPUT = "response_output"


class GuardrailStatus(StrEnum):
    PASSED = "passed"
    BLOCKED = "blocked"
    REQUIRES_APPROVAL = "requires_approval"
    WARNED = "warned"
    FAILED = "failed"


class GuardrailFailureMode(StrEnum):
    FAIL_OPEN = "fail_open"
    FAIL_CLOSED = "fail_closed"


class GuardrailResult(BaseModel):
    """Serializable result for one guardrail stage."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    stage: GuardrailStage
    status: GuardrailStatus
    failure_mode: GuardrailFailureMode = GuardrailFailureMode.FAIL_OPEN
    reason: str = ""
    model_visible_message: str = ""
    metadata: dict[str, str] = Field(default_factory=dict)

    @field_validator("reason", "model_visible_message")
    @classmethod
    def _bound_text(cls, value: str) -> str:
        return _bounded_text(value, _TEXT_LIMIT)

    @field_validator("metadata")
    @classmethod
    def _bound_metadata(cls, value: dict[str, str]) -> dict[str, str]:
        bounded: dict[str, str] = {}
        for key, raw in list(value.items())[:20]:
            if not key:
                continue
            bounded[key[:64]] = _bounded_text(str(raw), _METADATA_VALUE_LIMIT)
        return bounded

    @property
    def allows_execution(self) -> bool:
        return self.status in {GuardrailStatus.PASSED, GuardrailStatus.WARNED}

    def to_event_payload(self) -> dict[str, object]:
        payload: dict[str, object] = {
            "stage": self.stage.value,
            "status": self.status.value,
            "failure_mode": self.failure_mode.value,
        }
        if self.reason:
            payload["reason"] = self.reason
        if self.model_visible_message:
            payload["model_visible_message"] = self.model_visible_message
        if self.metadata:
            payload["metadata"] = dict(self.metadata)
        return payload

    @classmethod
    def passed(cls, stage: GuardrailStage, *, metadata: dict[str, str] | None = None) -> GuardrailResult:
        return cls(stage=stage, status=GuardrailStatus.PASSED, metadata=metadata or {})

    @classmethod
    def blocked(
        cls,
        stage: GuardrailStage,
        *,
        reason: str,
        model_visible_message: str = "This action was blocked by runtime policy.",
        failure_mode: GuardrailFailureMode = GuardrailFailureMode.FAIL_CLOSED,
        metadata: dict[str, str] | None = None,
    ) -> GuardrailResult:
        return cls(
            stage=stage,
            status=GuardrailStatus.BLOCKED,
            failure_mode=failure_mode,
            reason=reason,
            model_visible_message=model_visible_message,
            metadata=metadata or {},
        )

    @classmethod
    def requires_approval(
        cls,
        stage: GuardrailStage,
        *,
        reason: str,
        model_visible_message: str = "This action requires operator approval before execution.",
        metadata: dict[str, str] | None = None,
    ) -> GuardrailResult:
        return cls(
            stage=stage,
            status=GuardrailStatus.REQUIRES_APPROVAL,
            failure_mode=GuardrailFailureMode.FAIL_CLOSED,
            reason=reason,
            model_visible_message=model_visible_message,
            metadata=metadata or {},
        )

    @classmethod
    def warned(
        cls,
        stage: GuardrailStage,
        *,
        reason: str,
        failure_mode: GuardrailFailureMode = GuardrailFailureMode.FAIL_OPEN,
        metadata: dict[str, str] | None = None,
    ) -> GuardrailResult:
        return cls(
            stage=stage,
            status=GuardrailStatus.WARNED,
            failure_mode=failure_mode,
            reason=reason,
            metadata=metadata or {},
        )

    @classmethod
    def failed(
        cls,
        stage: GuardrailStage,
        *,
        reason: str,
        failure_mode: GuardrailFailureMode,
        metadata: dict[str, str] | None = None,
    ) -> GuardrailResult:
        return cls(
            stage=stage,
            status=GuardrailStatus.FAILED,
            failure_mode=failure_mode,
            reason=reason,
            metadata=metadata or {},
        )


def _bounded_text(value: str, max_chars: int) -> str:
    sanitized = _SANITIZER.sanitize(str(value))
    if len(sanitized) <= max_chars:
        return sanitized
    omitted = len(sanitized) - max_chars
    suffix = f"...[omitted {omitted} chars]"
    keep = max(max_chars - len(suffix), 0)
    return sanitized[:keep] + suffix


__all__ = [
    "GuardrailFailureMode",
    "GuardrailResult",
    "GuardrailStage",
    "GuardrailStatus",
]
