"""Sentiment-monitoring card callback handlers.

These actions are intentionally plugin-owned because their payloads encode
business concepts such as feedback queues and processed sentiment items.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import structlog

logger = structlog.get_logger("hive.plugins.notification.sentiment_card_actions")


async def handle_mark_feedback(
    project_id: str,
    feedback_ids: list[str],
    session_factory,
) -> None:
    """Mark feedback items as processed when a PM resolves a sentiment alert."""
    from sqlalchemy import update

    from hive.db.models import FeedbackQueue

    async with session_factory() as session:
        for feedback_id in feedback_ids:
            await session.execute(
                update(FeedbackQueue)
                .where(FeedbackQueue.id == int(feedback_id))
                .values(processed=True)
            )
        await session.commit()

    logger.info(
        "card.feedback_marked_handled",
        project_id=project_id,
        count=len(feedback_ids),
    )


async def dispatch_sentiment_card_action(
    action_value: Mapping[str, Any],
    session_factory,
) -> bool:
    """Handle plugin-owned card actions and report whether one matched."""
    action = str(action_value.get("action", ""))
    if action != "mark_feedback_handled":
        return False

    raw_feedback_ids = action_value.get("feedback_ids", [])
    feedback_ids = [str(item) for item in raw_feedback_ids] if isinstance(raw_feedback_ids, list) else []

    await handle_mark_feedback(
        project_id=str(action_value.get("project_id", "")),
        feedback_ids=feedback_ids,
        session_factory=session_factory,
    )
    return True
