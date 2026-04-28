from __future__ import annotations

import json

from hive.governance.approval_results import (
    ToolApprovalStatus,
    approval_result_from_change_review,
    approval_result_from_dev_task_decision,
    approval_result_from_post_run_review,
    expired_tool_approval_result,
    rejected_tool_approval_result,
)


def _message_content(result) -> dict[str, object]:
    return json.loads(result.to_tool_message()["content"])


def test_rejected_approval_result_serializes_model_visible_tool_message_without_private_comment() -> None:
    result = rejected_tool_approval_result(
        tool_use_id="tool_1",
        approval_request_id="approval_1",
        operator_comment="contains secret=super-private and a full internal note",
    )

    message = result.to_tool_message()
    content = _message_content(result)

    assert result.status is ToolApprovalStatus.REJECTED
    assert message["role"] == "tool"
    assert message["tool_use_id"] == "tool_1"
    assert content["approval_status"] == "rejected"
    assert "safer alternative" in content["message"]
    assert "super-private" not in message["content"]
    assert result.audit_metadata["operator_comment"] == "contains [REDACTED] and a full internal note"


def test_expired_approval_result_tells_model_not_to_repeat_side_effect() -> None:
    result = expired_tool_approval_result(
        tool_use_id="tool_expired",
        approval_request_id="approval_expired",
    )

    content = _message_content(result)

    assert result.status is ToolApprovalStatus.EXPIRED
    assert content["approval_status"] == "expired"
    assert "without repeating" in content["message"]


def test_change_review_results_map_to_shared_statuses_and_keep_domain_metadata_audit_only() -> None:
    rejected = approval_result_from_change_review(
        tool_use_id="tool_change",
        approval_request_id="approval_change",
        change_id=42,
        status="rejected",
        message="Change rejected. PM comment: password=do-not-leak",
    )
    applied = approval_result_from_change_review(
        tool_use_id="tool_change_2",
        approval_request_id="approval_change_2",
        change_id=43,
        status="applied",
        message="Change applied",
        commit_hash="abc123",
    )

    assert rejected.status is ToolApprovalStatus.REJECTED
    assert "do-not-leak" not in rejected.to_tool_message()["content"]
    assert rejected.audit_metadata["review_message"] == "Change rejected. PM comment: [REDACTED]"
    assert applied.status is ToolApprovalStatus.APPROVED
    assert applied.audit_metadata["commit_hash"] == "abc123"


def test_dev_task_and_post_run_review_decisions_convert_to_tool_approval_results() -> None:
    dev_reject = approval_result_from_dev_task_decision(
        tool_use_id="tool_dev",
        approval_request_id="approval_dev",
        task_id="task_1",
        approved=False,
        comment="operator says token=private-token",
    )
    post_review_noop = approval_result_from_post_run_review(
        tool_use_id="tool_review",
        approval_request_id="approval_review",
        candidate_id="candidate_1",
        candidate_status="noop",
        message="Candidate already handled",
    )

    assert dev_reject.status is ToolApprovalStatus.REJECTED
    assert dev_reject.audit_metadata["operator_comment"] == "operator says [REDACTED]"
    assert _message_content(dev_reject)["approval_status"] == "rejected"
    assert post_review_noop.status is ToolApprovalStatus.SUPERSEDED
    assert _message_content(post_review_noop)["approval_status"] == "superseded"


def test_failed_approval_result_marks_tool_message_error() -> None:
    result = approval_result_from_change_review(
        tool_use_id="tool_failed",
        approval_request_id="approval_failed",
        change_id=44,
        status="failed",
        message="apply failed",
    )

    message = result.to_tool_message()

    assert result.status is ToolApprovalStatus.FAILED
    assert message["is_error"] is True
