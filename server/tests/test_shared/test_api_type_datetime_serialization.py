"""Regression coverage for UTC-aware dashboard API timestamp serialization."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta, timezone

from packages.shared.api_types import ProjectSummary, QueenMonitorStatus


def test_shared_api_models_serialize_naive_datetimes_as_utc() -> None:
    payload = ProjectSummary(
        project_id="proj1",
        project_name="Project One",
        status="active",
        pm_user_id="pm1",
        keeper_status="active",
        scout_count=0,
        created_at=datetime(2026, 4, 30, 6, 42, 59),
    ).model_dump_json()

    assert json.loads(payload)["created_at"] == "2026-04-30T06:42:59Z"


def test_shared_api_models_convert_aware_datetimes_to_utc() -> None:
    plus_eight = timezone(timedelta(hours=8))
    payload = QueenMonitorStatus(
        agent_id="queen:__platform__",
        current_status="healthy",
        loaded_in_pool=True,
        active_agent_count=0,
        silent_agent_count=0,
        silent_keeper_count=0,
        anomalies_in_latest_window=0,
        restart_actions_in_latest_window=0,
        last_heartbeat_at=datetime(2026, 4, 30, 14, 42, 59, tzinfo=plus_eight),
        next_scheduled_run_at=datetime(2026, 4, 30, 7, 7, 0, tzinfo=UTC),
    ).model_dump_json()

    data = json.loads(payload)
    assert data["last_heartbeat_at"] == "2026-04-30T06:42:59Z"
    assert data["next_scheduled_run_at"] == "2026-04-30T07:07:00Z"
