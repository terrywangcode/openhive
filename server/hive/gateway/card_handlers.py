"""Async handlers for Feishu interactive card button callbacks.

Imported by main.py's card callback route. Kept in a separate module
so tests can import handlers without loading the full main.py (which
pulls in apscheduler and other heavy dependencies).
"""

from __future__ import annotations

import structlog

from hive.governance.change_control import GovernedChangeService

logger = structlog.get_logger("hive.gateway.card_handlers")


async def handle_mark_feedback(
    project_id: str,
    feedback_ids: list[str],
    session_factory,
) -> None:
    """Mark feedback items as processed when PM clicks 'Already handled'."""
    from sqlalchemy import update

    from hive.db.models import FeedbackQueue

    async with session_factory() as session:
        for fid in feedback_ids:
            await session.execute(update(FeedbackQueue).where(FeedbackQueue.id == int(fid)).values(processed=True))
        await session.commit()

    logger.info(
        "card.feedback_marked_handled",
        project_id=project_id,
        count=len(feedback_ids),
    )


async def handle_change_approval(
    project_id: str,
    change_id: str,
    approved: bool,
    operator_id: str,
    pool,
    session_factory,
    workspace,
) -> None:
    """Persist PM approval/rejection of a proposed change."""
    service = GovernedChangeService(
        project_id=project_id,
        session_factory=session_factory,
        workspace=workspace,
    )
    result = await service.review_change(
        change_id=int(change_id),
        approved=approved,
        approved_by=operator_id,
    )

    logger.info(
        "card.change_decision",
        change_id=change_id,
        approved=approved,
        operator_id=operator_id,
        status=result.status,
    )
