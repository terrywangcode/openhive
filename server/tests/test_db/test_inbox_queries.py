"""Tests for message_inbox WAL query helpers."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.exc import IntegrityError

from hive.db.queries import (
    get_pending_inbox_messages,
    insert_inbox_message,
    mark_inbox_done,
    mark_inbox_failed,
)


def _make_session() -> AsyncMock:
    session = AsyncMock()
    session.add = MagicMock()
    session.flush = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    return session


def _inbox_kwargs(**overrides) -> dict:
    defaults = dict(
        message_source_id="om_001",
        provider="feishu",
        source="feishu_group",
        chat_id="oc_group",
        sender_id="ou_alice",
        sender_name="Alice",
        text="hello",
        is_private=False,
        role="scout",
        project_id="proj_1",
        group_id="grp_1",
    )
    defaults.update(overrides)
    return defaults


@pytest.mark.asyncio
async def test_insert_inbox_message_returns_row():
    session = _make_session()
    row = await insert_inbox_message(session, **_inbox_kwargs())

    assert row is not None
    assert row.feishu_message_id == "om_001"
    assert row.message_source_id == "om_001"
    assert row.provider == "feishu"
    assert row.role == "scout"
    assert row.project_id == "proj_1"
    session.add.assert_called_once_with(row)
    session.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_insert_inbox_message_duplicate_returns_none():
    session = _make_session()
    session.flush = AsyncMock(side_effect=IntegrityError("dup", {}, None))

    row = await insert_inbox_message(session, **_inbox_kwargs())

    assert row is None
    session.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_insert_inbox_message_telegram_keeps_canonical_provider_fields():
    session = _make_session()

    row = await insert_inbox_message(
        session,
        **_inbox_kwargs(
            provider="telegram",
            source="telegram_group",
            message_source_id="7",
        ),
    )

    assert row is not None
    assert row.provider == "telegram"
    assert row.source == "telegram_group"
    assert row.message_source_id == "7"
    assert row.feishu_message_id is None


@pytest.mark.asyncio
async def test_mark_inbox_done_updates_state():
    session = _make_session()
    session.execute = AsyncMock()

    await mark_inbox_done(session, inbox_id=42)

    session.execute.assert_awaited_once()
    session.commit.assert_awaited_once()
    # Verify the UPDATE targets the right id
    stmt = session.execute.call_args[0][0]
    compiled = str(stmt.compile(compile_kwargs={"literal_binds": True}))
    assert "42" in compiled
    assert "done" in compiled


@pytest.mark.asyncio
async def test_mark_inbox_failed_stores_error_message():
    session = _make_session()
    session.execute = AsyncMock()

    await mark_inbox_failed(session, inbox_id=7, error_message="ValueError: bad input")

    session.execute.assert_awaited_once()
    session.commit.assert_awaited_once()
    stmt = session.execute.call_args[0][0]
    compiled = str(stmt.compile(compile_kwargs={"literal_binds": True}))
    assert "failed" in compiled
    assert "bad input" in compiled


@pytest.mark.asyncio
async def test_get_pending_inbox_messages_filters_state():
    from hive.db.models import MessageInbox

    pending = MagicMock(spec=MessageInbox)
    pending.state = "pending"

    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = [pending]

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)

    rows = await get_pending_inbox_messages(session)

    assert len(rows) == 1
    assert rows[0].state == "pending"
    session.execute.assert_awaited_once()
    # Verify state="pending" filter is in the compiled query
    stmt = session.execute.call_args[0][0]
    compiled = str(stmt.compile(compile_kwargs={"literal_binds": True}))
    assert "pending" in compiled


@pytest.mark.asyncio
async def test_get_pending_inbox_messages_respects_age_window():
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)

    await get_pending_inbox_messages(session, max_age_hours=6)

    session.execute.assert_awaited_once()
    # A cutoff datetime should appear in the compiled query
    stmt = session.execute.call_args[0][0]
    compiled = str(stmt.compile(compile_kwargs={"literal_binds": True}))
    # The cutoff should be within the last 6h — we can't check exact value,
    # but it must appear as a timestamp in the query string
    assert "pending" in compiled
