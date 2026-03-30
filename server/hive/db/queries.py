"""Common query helpers that operate outside of an agent scope (e.g., Gateway routing).

These functions are used by the Gateway layer to look up project / group mappings
without belonging to any particular agent's scope.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import structlog
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from hive.db.models import (
    ExecutionSpan,
    Group,
    InviteCode,
    LlmUsage,
    MessageInbox,
    PlatformAuthorizedUser,
    Project,
    ProjectChannel,
)

logger = structlog.get_logger("hive.db.queries")


async def get_project_by_pm_user(
    session: AsyncSession, user_id: str
) -> Project | None:
    """Return the active project bound to a PM.

    Checks two paths:
    1. Direct match: ``Project.pm_user_id == user_id`` (projects created via Feishu
       where pm_user_id stores the Feishu user ID directly).
    2. Indirect match via ``platform_authorized_users``: look up the platform user
       whose ``feishu_user_id`` matches, then find their project by username
       (projects created via the web Dashboard where pm_user_id is the username).
    """
    # Direct match (legacy Feishu-created projects)
    stmt = select(Project).where(
        Project.pm_user_id == user_id,
        Project.status == "active",
    )
    result = await session.execute(stmt)
    project = result.scalars().first()
    if project:
        return project

    # Indirect match via platform user's feishu_user_id → username → project
    user_result = await session.execute(
        select(PlatformAuthorizedUser.username).where(
            PlatformAuthorizedUser.feishu_user_id == user_id
        )
    )
    username = user_result.scalar_one_or_none()
    if not username:
        return None

    stmt2 = select(Project).where(
        Project.pm_user_id == username,
        Project.status == "active",
    )
    result2 = await session.execute(stmt2)
    return result2.scalars().first()


async def get_authorized_user(
    session: AsyncSession, feishu_user_id: str
) -> PlatformAuthorizedUser | None:
    """Return the platform-authorized user record by Feishu user ID, or None."""
    stmt = select(PlatformAuthorizedUser).where(
        PlatformAuthorizedUser.feishu_user_id == feishu_user_id
    )
    result = await session.execute(stmt)
    return result.scalars().first()


async def get_invite_code(
    session: AsyncSession, code: str
) -> InviteCode | None:
    """Return the invite code record, or None."""
    stmt = select(InviteCode).where(InviteCode.code == code)
    result = await session.execute(stmt)
    return result.scalars().first()


async def get_group_by_chat_and_app(
    session: AsyncSession, chat_id: str, app_id: str
) -> Group | None:
    """Return the group registered for (chat_id, feishu_app_id), or None.

    This is the primary routing query: given the chat_id of an incoming Feishu
    group message and the app_id that received it, find the Scout's Group record.

    Falls back to a chat_id-only lookup when:
    1. channel_id is NULL (legacy groups without channel binding), OR
    2. The JOIN returns nothing - this handles edge cases where the channel
       binding might be misconfigured but the group should still work.
    """
    stmt = (
        select(Group)
        .join(ProjectChannel, Group.channel_id == ProjectChannel.id)
        .where(Group.chat_id == chat_id, ProjectChannel.feishu_app_id == app_id)
    )
    result = await session.execute(stmt)
    group = result.scalars().first()
    if group is not None:
        return group

    # Fallback only for truly legacy rows that have no channel binding.
    # Never ignore app_id for channel-bound groups, otherwise one message can
    # be routed to the wrong Scout when multiple bots share the same chat.
    stmt2 = select(Group).where(Group.chat_id == chat_id, Group.channel_id.is_(None))
    result2 = await session.execute(stmt2)
    fallback = result2.scalars().first()
    if fallback is not None:
        logger.warning(
            "queries.get_group_by_chat_and_app.fallback",
            chat_id=chat_id,
            app_id=app_id,
            group_id=fallback.id,
            channel_id=fallback.channel_id,
            hint="Group found via fallback. Consider binding a channel for proper routing.",
        )
    return fallback


async def get_group_by_chat_id(
    session: AsyncSession, chat_id: str
) -> Group | None:
    """Return the group registered with a given Feishu chat_id, or None.

    Used by the global Feishu bot (platform-level) where a single app_id serves
    all projects. Prefer get_group_by_chat_and_app when app_id is known.
    """
    stmt = select(Group).where(Group.chat_id == chat_id)
    result = await session.execute(stmt)
    return result.scalars().first()


async def list_channels(
    session: AsyncSession, project_id: str
) -> list[ProjectChannel]:
    """Return all channels configured for a project."""
    stmt = select(ProjectChannel).where(ProjectChannel.project_id == project_id)
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_channel(
    session: AsyncSession, channel_id: str
) -> ProjectChannel | None:
    """Return a single channel by its PK, or None."""
    stmt = select(ProjectChannel).where(ProjectChannel.id == channel_id)
    result = await session.execute(stmt)
    return result.scalars().first()


async def list_active_projects(session: AsyncSession) -> list[Project]:
    """Return all active projects."""
    stmt = select(Project).where(Project.status == "active")
    result = await session.execute(stmt)
    return list(result.scalars().all())


# ---------------------------------------------------------------------------
# Token usage queries
# ---------------------------------------------------------------------------

@dataclass
class TokenUsageDayRow:
    """Aggregated token consumption for one model on one calendar day (UTC)."""

    date: str        # ISO date string, e.g. "2026-05-26"
    model: str
    input_tokens: int
    output_tokens: int


async def get_token_usage(
    session: AsyncSession, project_id: str, days: int = 7
) -> list[TokenUsageDayRow]:
    """Return daily token usage aggregated by model for the last *days* days.

    Results are sorted by date ascending, then model name.
    """
    since = datetime.now(UTC) - timedelta(days=days)
    stmt = (
        select(
            func.date(LlmUsage.created_at).label("date"),
            LlmUsage.model,
            func.sum(LlmUsage.input_tokens).label("input_tokens"),
            func.sum(LlmUsage.output_tokens).label("output_tokens"),
        )
        .where(
            LlmUsage.project_id == project_id,
            LlmUsage.created_at >= since,
        )
        .group_by(func.date(LlmUsage.created_at), LlmUsage.model)
        .order_by(func.date(LlmUsage.created_at), LlmUsage.model)
    )
    result = await session.execute(stmt)
    return [
        TokenUsageDayRow(
            date=str(row.date),
            model=row.model,
            input_tokens=int(row.input_tokens),
            output_tokens=int(row.output_tokens),
        )
        for row in result
    ]


# ---------------------------------------------------------------------------
# Message inbox (write-ahead log) queries
# ---------------------------------------------------------------------------


async def insert_inbox_message(
    session: AsyncSession,
    *,
    feishu_message_id: str,
    chat_id: str,
    sender_id: str | None,
    sender_name: str | None,
    text: str,
    is_private: bool,
    role: str,
    project_id: str,
    group_id: str | None,
) -> MessageInbox | None:
    """Insert a new inbox row and return it, or None on duplicate feishu_message_id."""
    row = MessageInbox(
        feishu_message_id=feishu_message_id,
        chat_id=chat_id,
        sender_id=sender_id,
        sender_name=sender_name,
        text=text,
        is_private=is_private,
        role=role,
        project_id=project_id,
        group_id=group_id,
    )
    session.add(row)
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        return None
    return row


async def mark_inbox_done(session: AsyncSession, inbox_id: int) -> None:
    """Mark an inbox row as done."""
    from sqlalchemy import update

    stmt = (
        update(MessageInbox)
        .where(MessageInbox.id == inbox_id)
        .values(state="done", completed_at=datetime.now(UTC).replace(tzinfo=None))
    )
    await session.execute(stmt)
    await session.commit()


async def mark_inbox_failed(
    session: AsyncSession, inbox_id: int, error_message: str
) -> None:
    """Mark an inbox row as failed and store the error message."""
    from sqlalchemy import update

    stmt = (
        update(MessageInbox)
        .where(MessageInbox.id == inbox_id)
        .values(
            state="failed",
            error_message=error_message,
            completed_at=datetime.now(UTC).replace(tzinfo=None),
        )
    )
    await session.execute(stmt)
    await session.commit()


async def get_pending_inbox_messages(
    session: AsyncSession, max_age_hours: int = 24
) -> list[MessageInbox]:
    """Return all pending inbox rows created within the last max_age_hours, oldest first."""
    since = datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=max_age_hours)
    stmt = (
        select(MessageInbox)
        .where(MessageInbox.state == "pending", MessageInbox.created_at >= since)
        .order_by(MessageInbox.created_at.asc())
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


# ---------------------------------------------------------------------------
# Execution span / trace queries
# ---------------------------------------------------------------------------


@dataclass
class TraceListRow:
    """One root span summarising an agent execution trace."""

    trace_id: str
    agent_id: str
    operation: str
    status: str
    duration_ms: int
    created_at: datetime


async def list_traces(
    session: AsyncSession, project_id: str, days: int = 7, limit: int = 50
) -> list[TraceListRow]:
    """Return root spans (parent_span_id IS NULL) for a project, newest first."""
    since = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=days)
    stmt = (
        select(ExecutionSpan)
        .where(
            ExecutionSpan.project_id == project_id,
            ExecutionSpan.parent_span_id.is_(None),
            ExecutionSpan.created_at >= since,
        )
        .order_by(ExecutionSpan.created_at.desc())
        .limit(limit)
    )
    result = await session.execute(stmt)
    return [
        TraceListRow(
            trace_id=row.trace_id,
            agent_id=row.agent_id,
            operation=row.operation,
            status=row.status,
            duration_ms=row.duration_ms,
            created_at=row.created_at,
        )
        for row in result.scalars().all()
    ]


async def get_trace_spans(
    session: AsyncSession, project_id: str, trace_id: str
) -> list[ExecutionSpan]:
    """Return all spans for a given trace_id, scoped to project, ordered by start_time."""
    stmt = (
        select(ExecutionSpan)
        .where(
            ExecutionSpan.project_id == project_id,
            ExecutionSpan.trace_id == trace_id,
        )
        .order_by(ExecutionSpan.start_time.asc())
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())
