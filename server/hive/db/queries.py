"""Common query helpers that operate outside of an agent scope (e.g., Gateway routing).

These functions are used by the Gateway layer to look up project / group mappings
without belonging to any particular agent's scope.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import structlog
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from hive.db.models import (
    AgentRun,
    AgentRunEvent,
    ConversationMessage,
    ConversationSession,
    DevTask,
    DevTaskEvent,
    ExecutionSpan,
    Group,
    InviteCode,
    KeeperPairingCode,
    LlmUsage,
    MessageInbox,
    PlatformAuthorizedUser,
    Project,
    ProjectChannel,
    ProjectPmBinding,
)

logger = structlog.get_logger("hive.db.queries")


def _naive_utc_now() -> datetime:
    """Return the current UTC time without tzinfo for naive DB timestamp columns."""
    return datetime.now(UTC).replace(tzinfo=None)


def _token_usage_since(days: int) -> datetime:
    """Return a naive UTC cutoff matching the llm_usage.created_at column type."""
    return _naive_utc_now() - timedelta(days=days)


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


async def has_project_pm_binding(
    session: AsyncSession,
    feishu_user_id: str,
) -> bool:
    """Return True when any active project is bound to this Feishu user."""
    stmt = (
        select(ProjectPmBinding.project_id)
        .join(Project, Project.id == ProjectPmBinding.project_id)
        .where(
            ProjectPmBinding.feishu_user_id == feishu_user_id,
            Project.status == "active",
        )
        .limit(1)
    )
    result = await session.execute(stmt)
    return result.first() is not None


async def get_project_pm_binding(
    session: AsyncSession,
    project_id: str,
) -> tuple[Project | None, ProjectPmBinding | None]:
    """Return the project row and its project-scoped PM binding, if any."""
    stmt = select(Project).where(Project.id == project_id, Project.status == "active")
    result = await session.execute(stmt)
    project = result.scalars().first()
    if project is None or not project.pm_user_id:
        return project, None

    binding_result = await session.execute(
        select(ProjectPmBinding).where(
            ProjectPmBinding.project_id == project_id
        )
    )
    binding = binding_result.scalars().first()
    if binding is None:
        binding = ProjectPmBinding(project_id=project_id, username=project.pm_user_id)
        session.add(binding)
        await session.flush()
    return project, binding


async def get_invite_code(
    session: AsyncSession, code: str
) -> InviteCode | None:
    """Return the invite code record, or None."""
    stmt = select(InviteCode).where(InviteCode.code == code)
    result = await session.execute(stmt)
    return result.scalars().first()


async def create_keeper_pairing_code(
    session: AsyncSession,
    *,
    project_id: str,
    username: str,
    created_by: str,
    expires_at: datetime,
) -> KeeperPairingCode:
    """Create and persist a one-time Keeper pairing code."""
    code = uuid.uuid4().hex[:12].upper()
    row = KeeperPairingCode(
        code=code,
        project_id=project_id,
        username=username,
        created_by=created_by,
        expires_at=expires_at,
    )
    session.add(row)
    await session.flush()
    return row


async def list_projects_for_pm_feishu_user(
    session: AsyncSession,
    *,
    feishu_user_id: str,
) -> list[Project]:
    """Return active projects bound to a Feishu user via project-scoped Keeper pairing."""
    stmt = (
        select(Project)
        .join(ProjectPmBinding, ProjectPmBinding.project_id == Project.id)
        .where(
            ProjectPmBinding.feishu_user_id == feishu_user_id,
            Project.status == "active",
        )
        .order_by(Project.created_at.desc())
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_keeper_pairing_code(
    session: AsyncSession,
    *,
    project_id: str,
    code: str,
) -> KeeperPairingCode | None:
    """Return one Keeper pairing code scoped to a project."""
    stmt = select(KeeperPairingCode).where(
        KeeperPairingCode.project_id == project_id,
        KeeperPairingCode.code == code,
    )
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
# Dev task queries
# ---------------------------------------------------------------------------


async def create_dev_task(
    session: AsyncSession,
    *,
    project_id: str,
    requested_by: str,
    requested_via_agent_id: str,
    backend: str,
    task_type: str,
    network_mode: str,
    target_paths: list[str],
    prompt: str,
    acceptance_criteria: list[str],
    workspace_path: str | None = None,
) -> DevTask:
    """Create and flush one dev task row."""
    row = DevTask(
        id=uuid.uuid4().hex,
        project_id=project_id,
        requested_by=requested_by,
        requested_via_agent_id=requested_via_agent_id,
        backend=backend,
        task_type=task_type,
        status="queued",
        network_mode=network_mode,
        workspace_path=workspace_path,
        target_paths=target_paths,
        prompt=prompt,
        acceptance_criteria=acceptance_criteria,
    )
    session.add(row)
    await session.flush()
    return row


async def create_dev_task_event(
    session: AsyncSession,
    *,
    task_id: str,
    project_id: str,
    event_type: str,
    payload: dict | None = None,
) -> DevTaskEvent:
    """Create and flush one dev task event row."""
    event = DevTaskEvent(
        task_id=task_id,
        project_id=project_id,
        event_type=event_type,
        payload=payload or {},
    )
    session.add(event)
    await session.flush()
    return event


async def get_dev_task(
    session: AsyncSession,
    *,
    project_id: str,
    task_id: str,
) -> DevTask | None:
    """Return one dev task by id within a project."""
    stmt = select(DevTask).where(
        DevTask.project_id == project_id,
        DevTask.id == task_id,
    )
    result = await session.execute(stmt)
    return result.scalars().first()


async def list_dev_task_events(
    session: AsyncSession,
    *,
    project_id: str,
    task_id: str,
) -> list[DevTaskEvent]:
    """Return ordered lifecycle events for one dev task."""
    stmt = (
        select(DevTaskEvent)
        .where(
            DevTaskEvent.project_id == project_id,
            DevTaskEvent.task_id == task_id,
        )
        .order_by(DevTaskEvent.created_at.asc(), DevTaskEvent.id.asc())
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


# ---------------------------------------------------------------------------
# Conversation session / transcript queries
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SessionPolicy:
    """Rotation policy for one conversation source."""

    inactivity_timeout: timedelta
    max_messages: int


def get_session_policy(source: str) -> SessionPolicy:
    """Return the rotation policy for a conversation source."""
    if source == "feishu_group":
        return SessionPolicy(inactivity_timeout=timedelta(minutes=45), max_messages=80)
    if source == "web":
        return SessionPolicy(inactivity_timeout=timedelta(hours=4), max_messages=120)
    return SessionPolicy(inactivity_timeout=timedelta(hours=4), max_messages=120)


async def choose_conversation_session(
    session: AsyncSession,
    *,
    project_id: str,
    agent_id: str,
    agent_role: str,
    source: str,
    counterparty_id: str | None,
    counterparty_name: str | None,
    group_id: str | None,
    manual_reset: bool = False,
    now: datetime | None = None,
) -> ConversationSession:
    """Return an active conversation session, rotating if required."""
    effective_now = now or datetime.now(UTC).replace(tzinfo=None)

    stmt = (
        select(ConversationSession)
        .where(
            ConversationSession.project_id == project_id,
            ConversationSession.agent_id == agent_id,
            ConversationSession.source == source,
            ConversationSession.status == "active",
        )
        .order_by(ConversationSession.last_message_at.desc())
    )
    if group_id is None:
        stmt = stmt.where(ConversationSession.group_id.is_(None))
    else:
        stmt = stmt.where(ConversationSession.group_id == group_id)
    if counterparty_id is None:
        stmt = stmt.where(ConversationSession.counterparty_id.is_(None))
    else:
        stmt = stmt.where(ConversationSession.counterparty_id == counterparty_id)

    result = await session.execute(stmt)
    existing = result.scalars().first()
    policy = get_session_policy(source)

    rotate_reason: str | None = None
    if existing is not None:
        if manual_reset:
            rotate_reason = "manual_reset"
        elif existing.message_count >= policy.max_messages:
            rotate_reason = "rotated"
        elif effective_now - existing.last_message_at >= policy.inactivity_timeout:
            rotate_reason = "rotated"

    if existing is not None and rotate_reason is None:
        return existing

    if existing is not None:
        existing.status = rotate_reason or "rotated"

    new_session = ConversationSession(
        id=uuid.uuid4().hex,
        project_id=project_id,
        agent_id=agent_id,
        agent_role=agent_role,
        source=source,
        counterparty_id=counterparty_id,
        counterparty_name=counterparty_name,
        group_id=group_id,
        status="active",
        message_count=0,
        started_at=effective_now,
        last_message_at=effective_now,
        last_trace_id="",
    )
    session.add(new_session)
    await session.flush()
    return new_session


async def append_conversation_message(
    session: AsyncSession,
    *,
    conversation: ConversationSession,
    project_id: str,
    agent_id: str,
    trace_id: str,
    role: str,
    content_text: str,
    sender_id: str | None,
    sender_name: str | None,
    message_source_id: str | None,
    content_json: dict | None = None,
    now: datetime | None = None,
) -> ConversationMessage:
    """Append one message to a conversation transcript and bump its counters."""
    effective_now = now or datetime.now(UTC).replace(tzinfo=None)
    message = ConversationMessage(
        id=uuid.uuid4().hex,
        session_id=conversation.id,
        project_id=project_id,
        agent_id=agent_id,
        trace_id=trace_id,
        role=role,
        sender_id=sender_id,
        sender_name=sender_name,
        content_text=content_text,
        content_json=content_json or {},
        message_source_id=message_source_id,
        created_at=effective_now,
    )
    conversation.message_count = int(conversation.message_count) + 1
    conversation.last_message_at = effective_now
    conversation.last_trace_id = trace_id
    session.add(message)
    await session.flush()
    return message


async def list_conversation_sessions(
    session: AsyncSession,
    *,
    project_id: str,
    agent_id: str | None = None,
    source: str | None = None,
    limit: int = 50,
) -> list[ConversationSession]:
    """Return stored sessions for a project, newest first."""
    stmt = (
        select(ConversationSession)
        .where(ConversationSession.project_id == project_id)
        .order_by(ConversationSession.last_message_at.desc())
        .limit(limit)
    )
    if agent_id:
        stmt = stmt.where(ConversationSession.agent_id == agent_id)
    if source:
        stmt = stmt.where(ConversationSession.source == source)
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_conversation_session(
    session: AsyncSession,
    *,
    project_id: str,
    session_id: str,
) -> ConversationSession | None:
    """Return one conversation session by id within a project."""
    stmt = select(ConversationSession).where(
        ConversationSession.project_id == project_id,
        ConversationSession.id == session_id,
    )
    result = await session.execute(stmt)
    return result.scalars().first()


async def list_conversation_messages(
    session: AsyncSession,
    *,
    project_id: str,
    session_id: str,
) -> list[ConversationMessage]:
    """Return ordered transcript messages for a session."""
    stmt = (
        select(ConversationMessage)
        .where(
            ConversationMessage.project_id == project_id,
            ConversationMessage.session_id == session_id,
        )
        .order_by(ConversationMessage.created_at.asc(), ConversationMessage.id.asc())
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def map_run_ids_for_trace_ids(
    session: AsyncSession,
    *,
    project_id: str,
    trace_ids: list[str],
) -> dict[str, str]:
    """Return trace_id -> run_id for known traces within a project."""
    unique_trace_ids = [trace_id for trace_id in dict.fromkeys(trace_ids) if trace_id]
    if not unique_trace_ids:
        return {}

    stmt = (
        select(AgentRun.trace_id, AgentRun.id)
        .where(
            AgentRun.project_id == project_id,
            AgentRun.trace_id.in_(unique_trace_ids),
        )
        .order_by(AgentRun.started_at.desc())
    )
    result = await session.execute(stmt)
    mapping: dict[str, str] = {}
    for trace_id, run_id in result:
        mapping.setdefault(trace_id, run_id)
    return mapping


async def list_agent_runs(
    session: AsyncSession,
    *,
    project_id: str,
    agent_id: str | None = None,
    status: str | None = None,
    limit: int = 50,
) -> list[AgentRunWithUsage]:
    """Return ordered agent runs for one project."""
    stmt = (
        select(AgentRun)
        .where(AgentRun.project_id == project_id)
        .order_by(AgentRun.started_at.desc())
        .limit(limit)
    )
    if agent_id:
        stmt = stmt.where(AgentRun.agent_id == agent_id)
    if status:
        stmt = stmt.where(AgentRun.status == status)
    result = await session.execute(stmt)
    rows = result.scalars().all()
    return [
        AgentRunWithUsage(
            id=row.id,
            trace_id=row.trace_id,
            project_id=row.project_id,
            agent_id=row.agent_id,
            role=row.role,
            invocation_source=row.invocation_source,
            sender_name=row.sender_name,
            status=row.status,
            llm_calls=int(row.llm_calls),
            tool_calls=int(row.tool_calls),
            total_input_tokens=int(row.total_input_tokens),
            total_output_tokens=int(row.total_output_tokens),
            duration_ms=row.duration_ms,
            error_message=row.error_message,
            started_at=row.started_at,
            finished_at=row.finished_at,
        )
        for row in rows
    ]


async def get_agent_run(
    session: AsyncSession,
    *,
    project_id: str,
    run_id: str,
) -> AgentRunWithUsage | None:
    """Return one agent run within a project."""
    stmt = select(AgentRun).where(AgentRun.project_id == project_id, AgentRun.id == run_id)
    result = await session.execute(stmt)
    row = result.scalars().first()
    if row is None:
        return None
    return AgentRunWithUsage(
        id=row.id,
        trace_id=row.trace_id,
        project_id=row.project_id,
        agent_id=row.agent_id,
        role=row.role,
        invocation_source=row.invocation_source,
        sender_name=row.sender_name,
        status=row.status,
        llm_calls=int(row.llm_calls),
        tool_calls=int(row.tool_calls),
        total_input_tokens=int(row.total_input_tokens),
        total_output_tokens=int(row.total_output_tokens),
        duration_ms=row.duration_ms,
        error_message=row.error_message,
        started_at=row.started_at,
        finished_at=row.finished_at,
    )


async def list_agent_run_events(
    session: AsyncSession,
    *,
    project_id: str,
    run_id: str,
) -> list[AgentRunEvent]:
    """Return ordered runtime events for one run."""
    stmt = (
        select(AgentRunEvent)
        .where(AgentRunEvent.project_id == project_id, AgentRunEvent.run_id == run_id)
        .order_by(AgentRunEvent.sequence_no.asc(), AgentRunEvent.id.asc())
    )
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


@dataclass
class TokenUsageScopeRow:
    """Aggregated token usage for one scope id and model."""

    scope_id: str
    model: str
    input_tokens: int
    output_tokens: int
    request_count: int
    estimated_cost_usd: float | None = None


@dataclass
class AgentRunWithUsage:
    """Summary row for one persisted runtime invocation."""

    id: str
    trace_id: str
    project_id: str
    agent_id: str
    role: str
    invocation_source: str
    sender_name: str | None
    status: str
    llm_calls: int
    tool_calls: int
    total_input_tokens: int
    total_output_tokens: int
    duration_ms: int | None
    error_message: str | None
    started_at: datetime
    finished_at: datetime | None


async def get_token_usage(
    session: AsyncSession, project_id: str, days: int = 7, agent_id: str | None = None
) -> list[TokenUsageDayRow]:
    """Return daily token usage aggregated by model for the last *days* days.

    Results are sorted by date ascending, then model name.
    """
    since = _token_usage_since(days)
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
    if agent_id:
        stmt = stmt.where(LlmUsage.agent_id == agent_id)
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


async def get_agent_token_usage_summary(
    session: AsyncSession, project_id: str, days: int = 7
) -> list[TokenUsageScopeRow]:
    """Return token usage aggregated by agent_id and model for a project."""
    since = _token_usage_since(days)
    stmt = (
        select(
            LlmUsage.agent_id.label("scope_id"),
            LlmUsage.model,
            func.sum(LlmUsage.input_tokens).label("input_tokens"),
            func.sum(LlmUsage.output_tokens).label("output_tokens"),
            func.count(LlmUsage.id).label("request_count"),
        )
        .where(
            LlmUsage.project_id == project_id,
            LlmUsage.created_at >= since,
        )
        .group_by(LlmUsage.agent_id, LlmUsage.model)
        .order_by(func.sum(LlmUsage.input_tokens + LlmUsage.output_tokens).desc())
    )
    result = await session.execute(stmt)
    return [
        TokenUsageScopeRow(
            scope_id=row.scope_id,
            model=row.model,
            input_tokens=int(row.input_tokens),
            output_tokens=int(row.output_tokens),
            request_count=int(row.request_count),
        )
        for row in result
    ]


async def get_project_token_usage_summary(
    session: AsyncSession, project_ids: list[str], days: int = 7
) -> list[TokenUsageScopeRow]:
    """Return token usage aggregated by project_id and model."""
    if not project_ids:
        return []

    since = _token_usage_since(days)
    stmt = (
        select(
            LlmUsage.project_id.label("scope_id"),
            LlmUsage.model,
            func.sum(LlmUsage.input_tokens).label("input_tokens"),
            func.sum(LlmUsage.output_tokens).label("output_tokens"),
            func.count(LlmUsage.id).label("request_count"),
        )
        .where(
            LlmUsage.project_id.in_(project_ids),
            LlmUsage.created_at >= since,
        )
        .group_by(LlmUsage.project_id, LlmUsage.model)
        .order_by(func.sum(LlmUsage.input_tokens + LlmUsage.output_tokens).desc())
    )
    result = await session.execute(stmt)
    return [
        TokenUsageScopeRow(
            scope_id=row.scope_id,
            model=row.model,
            input_tokens=int(row.input_tokens),
            output_tokens=int(row.output_tokens),
            request_count=int(row.request_count),
        )
        for row in result
    ]


async def get_session_token_usage_summary(
    session: AsyncSession, project_id: str, days: int = 7
) -> list[TokenUsageScopeRow]:
    """Return token usage aggregated by session_id and model for a project."""
    since = _token_usage_since(days)
    session_trace_pairs = (
        select(
            ConversationMessage.session_id.label("session_id"),
            ConversationMessage.trace_id.label("trace_id"),
        )
        .where(
            ConversationMessage.project_id == project_id,
            ConversationMessage.trace_id != "",
        )
        .distinct()
        .subquery()
    )
    stmt = (
        select(
            session_trace_pairs.c.session_id.label("scope_id"),
            LlmUsage.model,
            func.sum(LlmUsage.input_tokens).label("input_tokens"),
            func.sum(LlmUsage.output_tokens).label("output_tokens"),
            func.count(LlmUsage.id).label("request_count"),
        )
        .join(session_trace_pairs, session_trace_pairs.c.trace_id == LlmUsage.trace_id)
        .where(
            LlmUsage.project_id == project_id,
            LlmUsage.created_at >= since,
        )
        .group_by(session_trace_pairs.c.session_id, LlmUsage.model)
        .order_by(func.sum(LlmUsage.input_tokens + LlmUsage.output_tokens).desc())
    )
    result = await session.execute(stmt)
    return [
        TokenUsageScopeRow(
            scope_id=row.scope_id,
            model=row.model,
            input_tokens=int(row.input_tokens),
            output_tokens=int(row.output_tokens),
            request_count=int(row.request_count),
        )
        for row in result
    ]


async def get_account_token_usage(
    session: AsyncSession, project_ids: list[str], days: int = 7
) -> list[TokenUsageDayRow]:
    """Return daily token usage aggregated by model across visible projects."""
    if not project_ids:
        return []

    since = _token_usage_since(days)
    stmt = (
        select(
            func.date(LlmUsage.created_at).label("date"),
            LlmUsage.model,
            func.sum(LlmUsage.input_tokens).label("input_tokens"),
            func.sum(LlmUsage.output_tokens).label("output_tokens"),
        )
        .where(
            LlmUsage.project_id.in_(project_ids),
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
