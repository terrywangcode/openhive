from datetime import UTC, datetime
from unittest.mock import MagicMock

from hive.gateway.api.projects import _serialize_change


def _make_change(*, change_type: str):
    change = MagicMock()
    change.id = 1
    change.project_id = "proj1"
    change.agent_id = "keeper:proj1"
    change.change_type = change_type
    change.description = "audit row"
    change.triggered_by = "keeper"
    change.status = "applied"
    change.diff_content = None
    change.proposal_risk_level = None
    change.proposal_auto_apply = None
    change.proposal_application_safe = None
    change.proposal_metadata = None
    change.shadow_test_result = None
    change.created_at = datetime(2026, 4, 20, 9, 0, 0)
    return change


def test_serialize_change_accepts_capability_usage_change_type():
    record = _serialize_change(_make_change(change_type="capability_usage"))
    assert record.change_type == "capability_usage"


def test_serialize_change_accepts_prompt_test_review_change_type():
    record = _serialize_change(_make_change(change_type="prompt_test_review"))
    assert record.change_type == "prompt_test_review"


def test_serialize_change_accepts_admin_triggered_by():
    change = _make_change(change_type="manual")
    change.triggered_by = "admin"

    record = _serialize_change(change)

    assert record.triggered_by == "admin"


def test_serialize_change_marks_naive_db_timestamps_as_utc():
    record = _serialize_change(_make_change(change_type="capability_usage"))

    assert record.created_at.tzinfo is UTC
