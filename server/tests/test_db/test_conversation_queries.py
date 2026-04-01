"""Tests for conversation session/message query helpers."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest

from hive.db.queries import (
    SessionPolicy,
    append_conversation_message,
    choose_conversation_session,
    get_session_policy,
    list_conversation_messages,
    list_conversation_sessions,
)


def _make_session() -> AsyncMock:
    session = AsyncMock()
    session.add = MagicMock()
    session.flush = AsyncMock()
    session.execute = AsyncMock()
    session.commit = AsyncMock()
    return session


def _session_row(**overrides):
    row = MagicMock()
    row.id = overrides.get("id", "sess_1")
    row.project_id = overrides.get("project_id", "proj_1")
    row.agent_id = overrides.get("agent_id", "keeper:proj_1")
    row.agent_role = overrides.get("agent_role", "keeper")
    row.source = overrides.get("source", "feishu_private")
    row.counterparty_id = overrides.get("counterparty_id", "ou_pm")
    row.counterparty_name = overrides.get("counterparty_name", "PM")
    row.group_id = overrides.get("group_id")
    row.status = overrides.get("status", "active")
    row.message_count = overrides.get("message_count", 2)
    row.started_at = overrides.get("started_at", datetime(2026, 4, 1, 8, 0, 0))
    row.last_message_at = overrides.get("last_message_at", datetime(2026, 4, 1, 8, 5, 0))
    row.last_trace_id = overrides.get("last_trace_id", "trace_1")
    row.created_at = overrides.get("created_at", datetime(2026, 4, 1, 8, 0, 0))
    return row


def _message_row(**overrides):
    row = MagicMock()
    row.id = overrides.get("id", "msg_1")
    row.session_id = overrides.get("session_id", "sess_1")
    row.project_id = overrides.get("project_id", "proj_1")
    row.agent_id = overrides.get("agent_id", "keeper:proj_1")
    row.trace_id = overrides.get("trace_id", "trace_1")
    row.role = overrides.get("role", "user")
    row.sender_id = overrides.get("sender_id", "ou_pm")
    row.sender_name = overrides.get("sender_name", "PM")
    row.content_text = overrides.get("content_text", "hello")
    row.content_json = overrides.get("content_json", {})
    row.message_source_id = overrides.get("message_source_id", "om_1")
    row.created_at = overrides.get("created_at", datetime(2026, 4, 1, 8, 0, 0))
    return row


def _scalar_result(rows: list[object]) -> MagicMock:
    result = MagicMock()
    result.scalars.return_value.all.return_value = rows
    result.scalars.return_value.first.return_value = rows[0] if rows else None
    return result


@pytest.mark.asyncio
async def test_choose_conversation_session_reuses_recent_active_session():
    db = _make_session()
    existing = _session_row()
    db.execute.return_value = _scalar_result([existing])

    result = await choose_conversation_session(
        db,
        project_id="proj_1",
        agent_id="keeper:proj_1",
        agent_role="keeper",
        source="feishu_private",
        counterparty_id="ou_pm",
        counterparty_name="PM",
        group_id=None,
        manual_reset=False,
        now=datetime(2026, 4, 1, 8, 30, 0),
    )

    assert result.id == "sess_1"
    db.add.assert_not_called()


@pytest.mark.asyncio
async def test_choose_conversation_session_rotates_on_inactivity():
    db = _make_session()
    existing = _session_row(last_message_at=datetime(2026, 4, 1, 0, 0, 0))
    db.execute.return_value = _scalar_result([existing])

    result = await choose_conversation_session(
        db,
        project_id="proj_1",
        agent_id="keeper:proj_1",
        agent_role="keeper",
        source="feishu_private",
        counterparty_id="ou_pm",
        counterparty_name="PM",
        group_id=None,
        manual_reset=False,
        now=datetime(2026, 4, 1, 8, 30, 0),
    )

    assert result is not existing
    assert existing.status == "rotated"
    db.add.assert_called_once_with(result)
    db.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_choose_conversation_session_rotates_on_manual_reset():
    db = _make_session()
    existing = _session_row()
    db.execute.return_value = _scalar_result([existing])

    result = await choose_conversation_session(
        db,
        project_id="proj_1",
        agent_id="keeper:proj_1",
        agent_role="keeper",
        source="feishu_private",
        counterparty_id="ou_pm",
        counterparty_name="PM",
        group_id=None,
        manual_reset=True,
        now=datetime(2026, 4, 1, 8, 30, 0),
    )

    assert result is not existing
    assert existing.status == "manual_reset"


@pytest.mark.asyncio
async def test_append_conversation_message_updates_session_counters():
    db = _make_session()
    convo = _session_row(message_count=3, last_message_at=datetime(2026, 4, 1, 8, 5, 0))

    msg = await append_conversation_message(
        db,
        conversation=convo,
        project_id="proj_1",
        agent_id="keeper:proj_1",
        trace_id="trace_2",
        role="assistant",
        content_text="reply",
        sender_id=None,
        sender_name="Keeper",
        message_source_id=None,
        now=datetime(2026, 4, 1, 8, 6, 0),
    )

    assert convo.message_count == 4
    assert convo.last_trace_id == "trace_2"
    assert convo.last_message_at == datetime(2026, 4, 1, 8, 6, 0)
    assert msg.content_text == "reply"
    db.add.assert_called_once_with(msg)
    db.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_list_conversation_sessions_returns_rows():
    db = _make_session()
    row = _session_row()
    db.execute.return_value = _scalar_result([row])

    rows = await list_conversation_sessions(db, project_id="proj_1", limit=20)

    assert len(rows) == 1
    assert rows[0].id == "sess_1"


@pytest.mark.asyncio
async def test_list_conversation_messages_returns_rows():
    db = _make_session()
    row = _message_row()
    db.execute.return_value = _scalar_result([row])

    rows = await list_conversation_messages(db, project_id="proj_1", session_id="sess_1")

    assert len(rows) == 1
    assert rows[0].id == "msg_1"


def test_get_session_policy_for_feishu_private():
    policy = get_session_policy("feishu_private")

    assert isinstance(policy, SessionPolicy)
    assert policy.max_messages == 120
    assert policy.inactivity_timeout == timedelta(hours=4)


def test_get_session_policy_for_feishu_group():
    policy = get_session_policy("feishu_group")

    assert policy.max_messages == 80
    assert policy.inactivity_timeout == timedelta(minutes=45)
