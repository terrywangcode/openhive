"""Tests for plugin-owned sentiment Feishu card callback handlers."""

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock

import pytest

from hive.plugins.notification.sentiment_card_actions import (
    dispatch_sentiment_card_action,
    handle_mark_feedback,
)


@pytest.mark.asyncio
async def test_handle_mark_feedback_marks_rows_processed():
    """handle_mark_feedback updates FeedbackQueue rows to processed=True."""
    session = AsyncMock()
    session.execute = AsyncMock()
    session.commit = AsyncMock()

    @asynccontextmanager
    async def session_factory():
        yield session

    await handle_mark_feedback(
        project_id="proj1",
        feedback_ids=["10", "11"],
        session_factory=session_factory,
    )

    assert session.execute.call_count == 2
    session.commit.assert_called_once()


@pytest.mark.asyncio
async def test_handle_mark_feedback_empty_list_commits_nothing():
    """Empty feedback_ids list triggers no UPDATE statements and still commits."""
    session = AsyncMock()
    session.execute = AsyncMock()
    session.commit = AsyncMock()

    @asynccontextmanager
    async def session_factory():
        yield session

    await handle_mark_feedback(
        project_id="proj1",
        feedback_ids=[],
        session_factory=session_factory,
    )

    session.execute.assert_not_called()
    session.commit.assert_called_once()


@pytest.mark.asyncio
async def test_dispatch_sentiment_card_action_handles_feedback_action():
    session = AsyncMock()
    session.execute = AsyncMock()
    session.commit = AsyncMock()

    @asynccontextmanager
    async def session_factory():
        yield session

    handled = await dispatch_sentiment_card_action(
        action_value={
            "action": "mark_feedback_handled",
            "project_id": "proj1",
            "feedback_ids": [10, 11],
        },
        session_factory=session_factory,
    )

    assert handled is True
    assert session.execute.call_count == 2


@pytest.mark.asyncio
async def test_dispatch_sentiment_card_action_ignores_unknown_action():
    session = AsyncMock()
    session.execute = AsyncMock()
    session.commit = AsyncMock()

    @asynccontextmanager
    async def session_factory():
        yield session

    handled = await dispatch_sentiment_card_action(
        action_value={"action": "unknown_action"},
        session_factory=session_factory,
    )

    assert handled is False
    session.execute.assert_not_called()
    session.commit.assert_not_called()
