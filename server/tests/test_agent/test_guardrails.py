from __future__ import annotations

import pytest
from pydantic import ValidationError

from hive.agent.guardrails import (
    GuardrailFailureMode,
    GuardrailResult,
    GuardrailStage,
    GuardrailStatus,
)


def test_guardrail_passed_result_is_serializable_and_allows_execution() -> None:
    result = GuardrailResult.passed(GuardrailStage.INPUT, metadata={"message_count": "2"})

    assert result.status is GuardrailStatus.PASSED
    assert result.allows_execution is True
    assert result.to_event_payload() == {
        "stage": "input",
        "status": "passed",
        "failure_mode": "fail_open",
        "metadata": {"message_count": "2"},
    }


def test_guardrail_blocked_result_is_fail_closed_and_sanitized() -> None:
    result = GuardrailResult.blocked(
        GuardrailStage.TOOL_INPUT,
        reason="command includes password=super-secret",
        metadata={"argv": "run --token=private-token"},
    )

    payload = result.to_event_payload()

    assert result.status is GuardrailStatus.BLOCKED
    assert result.failure_mode is GuardrailFailureMode.FAIL_CLOSED
    assert result.allows_execution is False
    assert payload["reason"] == "command includes [REDACTED]"
    assert payload["metadata"] == {"argv": "run --[REDACTED]"}


def test_guardrail_requires_approval_and_warned_statuses_are_explicit() -> None:
    approval = GuardrailResult.requires_approval(
        GuardrailStage.TOOL_INPUT,
        reason="workspace patch needs operator review",
    )
    warning = GuardrailResult.warned(
        GuardrailStage.RESPONSE_OUTPUT,
        reason="response omitted optional channel metadata",
    )

    assert approval.status is GuardrailStatus.REQUIRES_APPROVAL
    assert approval.allows_execution is False
    assert "requires operator approval" in approval.model_visible_message
    assert warning.status is GuardrailStatus.WARNED
    assert warning.allows_execution is True


def test_guardrail_failed_result_preserves_failure_mode() -> None:
    result = GuardrailResult.failed(
        GuardrailStage.TOOL_OUTPUT,
        reason="output classifier unavailable",
        failure_mode=GuardrailFailureMode.FAIL_OPEN,
    )

    assert result.status is GuardrailStatus.FAILED
    assert result.failure_mode is GuardrailFailureMode.FAIL_OPEN
    assert result.allows_execution is False


def test_guardrail_result_rejects_unknown_status_payload() -> None:
    with pytest.raises(ValidationError):
        GuardrailResult.model_validate(
            {
                "stage": "tool_input",
                "status": "maybe",
            }
        )
