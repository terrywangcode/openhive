"""Common query helpers that operate outside of an agent scope (e.g., Gateway routing).

These functions are used by the Gateway layer to look up project / group mappings
without belonging to any particular agent's scope.
"""

from __future__ import annotations

import inspect
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Protocol, cast

import structlog
from packages.shared.api_types import FlatMap
from sqlalchemy import and_, false, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from hive.agent.model_pricing import default_pricing_for_model, infer_provider_id_for_model
from hive.db.models import (
    AgentMemoryEntry,
    AgentRun,
    AgentRunEvent,
    AgentSessionSummary,
    CapabilityBundleAssignment,
    ConversationMessage,
    ConversationSession,
    DevTask,
    DevTaskCheckpoint,
    DevTaskEvent,
    ExecutionSpan,
    ExtensionAssignment,
    Group,
    InviteCode,
    KeeperPairingCode,
    LLMProviderModel,
    LlmUsage,
    MessageInbox,
    PlatformAuthorizedUser,
    Project,
    ProjectChannel,
    ProjectPmBinding,
    SandboxRun,
    SandboxRunAttempt,
    TokenUsageRollup,
    ToolArtifact,
)

logger = structlog.get_logger("hive.db.queries")

_ACCOUNT_ROLLUP_PROJECT_SENTINEL = "__account__"

class ExternalIdentityConflictError(RuntimeError):
    """Raised when one external identity is already bound to another account."""


@dataclass(slots=True)
class ConversationMessagePageRows:
    """One bounded transcript slice plus whether older history still exists."""

    messages: list[ConversationMessage]
    has_more_before: bool


def _naive_utc_now() -> datetime:
    """Return the current UTC time without tzinfo for naive DB timestamp columns."""
    return datetime.now(UTC).replace(tzinfo=None)


def _token_usage_since(days: int) -> datetime:
    """Return a naive UTC cutoff matching the llm_usage.created_at column type."""
    return _naive_utc_now() - timedelta(days=days)


def _token_bucket_start(created_at: datetime | None) -> datetime:
    effective = created_at or _naive_utc_now()
    return effective.replace(hour=0, minute=0, second=0, microsecond=0)


def _normalize_identity_parts(*, provider: str, external_user_id: str) -> tuple[str, str]:
    normalized_provider = provider.strip()
    normalized_user_id = external_user_id.strip()
    if not normalized_provider:
        raise ValueError("Provider must not be empty.")
    if not normalized_user_id:
        raise ValueError("External user ID must not be empty.")
    return normalized_provider, normalized_user_id


class _ProjectPmUserRow(Protocol):
    pm_user_id: str | None


class _AuthorizedUserBindingRow(Protocol):
    username: str
    external_identity_provider: str | None
    external_user_id: str | None
    feishu_user_id: str | None


class _ProjectPmBindingRow(Protocol):
    username: str
    provider: str | None
    external_user_id: str | None
    feishu_user_id: str | None


class _KeeperPairingCodeRow(Protocol):
    used_by_provider: str | None
    used_by_external_user_id: str | None
    used_by_feishu_user_id: str | None
    used_at: datetime | None


class _SandboxRunMutableRow(Protocol):
    status: str
    pid: int | None
    last_heartbeat: datetime | None
    finished_at: datetime | None


class _SandboxRunAttemptMutableRow(Protocol):
    status: str
    pid: int | None
    last_heartbeat: datetime | None
    finished_at: datetime | None


class _ConversationSessionRow(Protocol):
    id: str
    project_id: str
    agent_id: str
    agent_role: str
    source: str
    counterparty_id: str | None
    counterparty_name: str | None
    group_id: str | None
    status: str
    message_count: int
    started_at: datetime
    last_message_at: datetime
    last_trace_id: str | None


class _AgentSessionSummaryRow(Protocol):
    summary_text: str
    message_count: int
    refreshed_at: datetime


class _AgentRunRow(Protocol):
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


class _ToolArtifactRow(Protocol):
    id: str
    run_id: str
    trace_id: str
    project_id: str
    agent_id: str
    tool_use_id: str | None
    tool_name: str
    execution_context: str
    execution_name: str
    artifact_class: str
    summary_text: str
    raw_size_chars: int
    content_sha256: str
    extra: Mapping[str, object] | None
    created_at: datetime
    full_content: str | None


class _AgentMemoryEntryRow(Protocol):
    id: str
    project_id: str
    agent_id: str
    run_id: str | None
    session_id: str | None
    trace_id: str
    source_event: str
    storage_path: str
    content_text: str
    content_hash: str
    extra: Mapping[str, object] | None
    created_at: datetime


class _ExtensionAssignmentRow(Protocol):
    project_id: str
    extension_id: str
    version: str
    assignment_type: str
    agent_id: str | None
    enabled: bool
    assigned_by: str
    assigned_at: datetime


class _CapabilityBundleAssignmentRow(Protocol):
    project_id: str
    bundle_id: str
    assignment_type: str
    agent_id: str | None
    assigned_by: str
    assigned_at: datetime


class _LlmUsageRow(Protocol):
    id: str
    session_id: str | None
    created_at: datetime
    agent_id: str
    model: str
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int


class _TraceSpanRow(Protocol):
    trace_id: str
    agent_id: str
    operation: str
    status: str
    duration_ms: int
    created_at: datetime


def _as_project_pm_user_row(row: object) -> _ProjectPmUserRow:
    return cast(_ProjectPmUserRow, row)


def _as_authorized_user_binding_row(row: PlatformAuthorizedUser) -> _AuthorizedUserBindingRow:
    return cast(_AuthorizedUserBindingRow, row)


def _as_project_pm_binding_row(row: ProjectPmBinding) -> _ProjectPmBindingRow:
    return cast(_ProjectPmBindingRow, row)


def _as_keeper_pairing_code_row(row: KeeperPairingCode) -> _KeeperPairingCodeRow:
    return cast(_KeeperPairingCodeRow, row)


def _as_sandbox_run_mutable_row(row: SandboxRun) -> _SandboxRunMutableRow:
    return cast(_SandboxRunMutableRow, row)


def _as_sandbox_run_attempt_mutable_row(row: SandboxRunAttempt) -> _SandboxRunAttemptMutableRow:
    return cast(_SandboxRunAttemptMutableRow, row)


def _as_conversation_session_row(row: object) -> _ConversationSessionRow:
    return cast(_ConversationSessionRow, row)


def _as_agent_session_summary_row(row: AgentSessionSummary) -> _AgentSessionSummaryRow:
    return cast(_AgentSessionSummaryRow, row)


def _as_agent_run_row(row: object) -> _AgentRunRow:
    return cast(_AgentRunRow, row)


def _as_tool_artifact_row(row: ToolArtifact) -> _ToolArtifactRow:
    return cast(_ToolArtifactRow, row)


def _as_agent_memory_entry_row(row: AgentMemoryEntry) -> _AgentMemoryEntryRow:
    return cast(_AgentMemoryEntryRow, row)


def _as_extension_assignment_row(row: ExtensionAssignment) -> _ExtensionAssignmentRow:
    return cast(_ExtensionAssignmentRow, row)


def _as_capability_bundle_assignment_row(row: CapabilityBundleAssignment) -> _CapabilityBundleAssignmentRow:
    return cast(_CapabilityBundleAssignmentRow, row)


def _as_llm_usage_row(row: object) -> _LlmUsageRow:
    return cast(_LlmUsageRow, row)


def _as_trace_span_row(row: object) -> _TraceSpanRow:
    return cast(_TraceSpanRow, row)


def _metadata_dict(value: Mapping[str, object] | None) -> dict[str, object]:
    if value is None:
        return {}
    return {str(key): item for key, item in value.items()}


def _to_agent_run_with_usage(row: object) -> AgentRunWithUsage:
    run = _as_agent_run_row(row)
    return AgentRunWithUsage(
        id=run.id,
        trace_id=run.trace_id,
        project_id=run.project_id,
        agent_id=run.agent_id,
        role=run.role,
        invocation_source=run.invocation_source,
        sender_name=run.sender_name,
        status=run.status,
        llm_calls=run.llm_calls,
        tool_calls=run.tool_calls,
        total_input_tokens=run.total_input_tokens,
        total_output_tokens=run.total_output_tokens,
        duration_ms=run.duration_ms,
        error_message=run.error_message,
        started_at=run.started_at,
        finished_at=run.finished_at,
    )


def _to_trace_list_row(row: object) -> TraceListRow:
    span = _as_trace_span_row(row)
    return TraceListRow(
        trace_id=span.trace_id,
        agent_id=span.agent_id,
        operation=span.operation,
        status=span.status,
        duration_ms=span.duration_ms,
        created_at=span.created_at,
    )


async def _get_project_account_scope_id(
    session: AsyncSession,
    *,
    project_id: str,
) -> str | None:
    """Return the owning PM/account id for one project, if the project has one."""
    result = await session.execute(select(Project.pm_user_id).where(Project.id == project_id))
    account_id = result.scalar_one_or_none()
    if account_id is None:
        return None
    normalized = account_id.strip()
    return normalized or None


def estimate_usage_cost_usd(
    *,
    input_tokens: int,
    output_tokens: int,
    input_price_usd_per_million: Decimal | None,
    output_price_usd_per_million: Decimal | None,
    cache_read_tokens: int = 0,
    cache_write_tokens: int = 0,
    cache_read_price_usd_per_million: Decimal | None = None,
    cache_write_price_usd_per_million: Decimal | None = None,
) -> Decimal | None:
    if input_price_usd_per_million is None or output_price_usd_per_million is None:
        return None
    cost = (Decimal(input_tokens) / Decimal(1_000_000)) * input_price_usd_per_million
    cost += (Decimal(output_tokens) / Decimal(1_000_000)) * output_price_usd_per_million
    if cache_read_price_usd_per_million is not None:
        cost += (Decimal(cache_read_tokens) / Decimal(1_000_000)) * cache_read_price_usd_per_million
    if cache_write_price_usd_per_million is not None:
        cost += (Decimal(cache_write_tokens) / Decimal(1_000_000)) * cache_write_price_usd_per_million
    return cost


def _optional_decimal(value: object) -> Decimal | None:
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int | float | str):
        return Decimal(str(value))
    return None


async def get_project_by_pm_external_identity(
    session: AsyncSession,
    *,
    provider: str,
    external_user_id: str,
) -> Project | None:
    """Return one active project owned by the platform user bound to this identity."""
    normalized_provider, normalized_user_id = _normalize_identity_parts(
        provider=provider,
        external_user_id=external_user_id,
    )
    if normalized_provider == "feishu":
        stmt = select(Project).where(
            Project.pm_user_id == normalized_user_id,
            Project.status == "active",
        )
        result = await session.execute(stmt)
        project = result.scalars().first()
        if project:
            return project

    user_result = await session.execute(
        select(PlatformAuthorizedUser.username).where(
            or_(
                and_(
                    PlatformAuthorizedUser.external_identity_provider == normalized_provider,
                    PlatformAuthorizedUser.external_user_id == normalized_user_id,
                ),
                PlatformAuthorizedUser.feishu_user_id == normalized_user_id
                if normalized_provider == "feishu"
                else false(),
            )
        )
    )
    username = user_result.scalar_one_or_none()
    if not username:
        return None

    project_result = await session.execute(
        select(Project).where(
            Project.pm_user_id == username,
            Project.status == "active",
        )
    )
    return project_result.scalars().first()


async def get_project_by_pm_user(session: AsyncSession, user_id: str) -> Project | None:
    """Return the active project bound to a Feishu PM user.

    This compatibility wrapper preserves the older Feishu-only call sites while
    the gateway moves to provider-aware identities.
    """
    return await get_project_by_pm_external_identity(
        session,
        provider="feishu",
        external_user_id=user_id,
    )


async def get_authorized_user_by_external_identity(
    session: AsyncSession,
    *,
    provider: str,
    external_user_id: str,
) -> PlatformAuthorizedUser | None:
    """Return one platform user by provider-scoped external identity."""
    normalized_provider, normalized_user_id = _normalize_identity_parts(
        provider=provider,
        external_user_id=external_user_id,
    )
    stmt = select(PlatformAuthorizedUser).where(
        PlatformAuthorizedUser.external_identity_provider == normalized_provider,
        PlatformAuthorizedUser.external_user_id == normalized_user_id,
    )
    result = await session.execute(stmt)
    user = result.scalars().first()
    if user is not None or normalized_provider != "feishu":
        return user

    legacy_stmt = select(PlatformAuthorizedUser).where(PlatformAuthorizedUser.feishu_user_id == normalized_user_id)
    legacy_result = await session.execute(legacy_stmt)
    return legacy_result.scalars().first()


async def bind_authorized_user_external_identity(
    session: AsyncSession,
    *,
    user: PlatformAuthorizedUser,
    provider: str,
    external_user_id: str,
) -> PlatformAuthorizedUser:
    """Bind one provider-scoped external identity to one platform user."""
    normalized_provider, normalized_user_id = _normalize_identity_parts(
        provider=provider,
        external_user_id=external_user_id,
    )
    user_row = _as_authorized_user_binding_row(user)
    duplicate_stmt = select(PlatformAuthorizedUser).where(
        PlatformAuthorizedUser.username != user_row.username,
        or_(
            and_(
                PlatformAuthorizedUser.external_identity_provider == normalized_provider,
                PlatformAuthorizedUser.external_user_id == normalized_user_id,
            ),
            PlatformAuthorizedUser.feishu_user_id == normalized_user_id if normalized_provider == "feishu" else false(),
        ),
    )
    duplicate_result = await session.execute(duplicate_stmt)
    if duplicate_result.scalars().first() is not None:
        raise ExternalIdentityConflictError(
            f"External identity {normalized_provider}:{normalized_user_id} is already bound to another account."
        )

    user_row.external_identity_provider = normalized_provider
    user_row.external_user_id = normalized_user_id
    if normalized_provider == "feishu":
        user_row.feishu_user_id = normalized_user_id
    await session.flush()
    return user


async def get_authorized_user(session: AsyncSession, feishu_user_id: str) -> PlatformAuthorizedUser | None:
    """Return the platform-authorized user record by Feishu user ID, or None."""
    return await get_authorized_user_by_external_identity(
        session,
        provider="feishu",
        external_user_id=feishu_user_id,
    )


async def has_project_pm_binding_for_external_identity(
    session: AsyncSession,
    *,
    provider: str,
    external_user_id: str,
) -> bool:
    """Return True when any active project is bound to this external identity."""
    normalized_provider, normalized_user_id = _normalize_identity_parts(
        provider=provider,
        external_user_id=external_user_id,
    )
    stmt = (
        select(ProjectPmBinding.project_id)
        .join(Project, Project.id == ProjectPmBinding.project_id)
        .where(
            or_(
                and_(
                    ProjectPmBinding.provider == normalized_provider,
                    ProjectPmBinding.external_user_id == normalized_user_id,
                ),
                ProjectPmBinding.feishu_user_id == normalized_user_id if normalized_provider == "feishu" else false(),
            ),
            Project.status == "active",
        )
        .limit(1)
    )
    result = await session.execute(stmt)
    return result.first() is not None


async def has_project_pm_binding(
    session: AsyncSession,
    feishu_user_id: str,
) -> bool:
    """Return True when any active project is bound to this Feishu user."""
    return await has_project_pm_binding_for_external_identity(
        session,
        provider="feishu",
        external_user_id=feishu_user_id,
    )


async def get_project_pm_binding(
    session: AsyncSession,
    project_id: str,
) -> tuple[Project | None, ProjectPmBinding | None]:
    """Return the project row and its project-scoped PM binding, if any.

    ``projects.pm_user_id`` is the owner's platform username. The matching
    provider-aware PM binding lives in ``project_pm_bindings``.
    """
    stmt = select(Project).where(Project.id == project_id, Project.status == "active")
    result = await session.execute(stmt)
    project = result.scalars().first()
    if project is None:
        return project, None
    project_row = _as_project_pm_user_row(project)
    if not project_row.pm_user_id:
        return project, None

    binding_result = await session.execute(select(ProjectPmBinding).where(ProjectPmBinding.project_id == project_id))
    binding = binding_result.scalars().first()
    if binding is None:
        binding = ProjectPmBinding(project_id=project_id, username=project_row.pm_user_id)
        session.add(binding)
        await session.flush()
    return project, binding


async def bind_project_pm_external_identity(
    session: AsyncSession,
    *,
    project_id: str,
    username: str,
    provider: str,
    external_user_id: str,
) -> ProjectPmBinding:
    """Bind one project's PM slot to a provider-scoped external identity."""
    normalized_provider, normalized_user_id = _normalize_identity_parts(
        provider=provider,
        external_user_id=external_user_id,
    )
    _project, binding = await get_project_pm_binding(session, project_id)
    if binding is None:
        raise ValueError(f"Project {project_id!r} has no PM binding row.")
    binding_row = _as_project_pm_binding_row(binding)

    binding_row.username = username
    binding_row.provider = normalized_provider
    binding_row.external_user_id = normalized_user_id
    if normalized_provider == "feishu":
        binding_row.feishu_user_id = normalized_user_id
    await session.flush()
    return binding


async def get_project_pm_feishu_user_id(
    session: AsyncSession,
    *,
    project_id: str,
) -> str | None:
    """Return the project-bound PM Feishu user ID, if one exists."""
    _, binding = await get_project_pm_binding(session, project_id)
    if binding is None:
        return None
    binding_row = _as_project_pm_binding_row(binding)
    candidate = binding_row.external_user_id if binding_row.provider == "feishu" else binding_row.feishu_user_id
    if not candidate:
        return None
    normalized = candidate.strip()
    return normalized or None


async def get_invite_code(session: AsyncSession, code: str) -> InviteCode | None:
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


async def mark_keeper_pairing_code_used(
    session: AsyncSession,
    *,
    row: KeeperPairingCode,
    provider: str,
    external_user_id: str,
    used_at: datetime,
) -> KeeperPairingCode:
    """Persist provider-aware consumption metadata for one pairing code."""
    normalized_provider, normalized_user_id = _normalize_identity_parts(
        provider=provider,
        external_user_id=external_user_id,
    )
    pairing_row = _as_keeper_pairing_code_row(row)
    pairing_row.used_by_provider = normalized_provider
    pairing_row.used_by_external_user_id = normalized_user_id
    if normalized_provider == "feishu":
        pairing_row.used_by_feishu_user_id = normalized_user_id
    pairing_row.used_at = used_at
    await session.flush()
    return row


async def list_projects_for_pm_external_identity(
    session: AsyncSession,
    *,
    provider: str,
    external_user_id: str,
) -> list[Project]:
    """Return active projects bound to one provider-aware PM identity."""
    bindings = await list_project_pm_bindings_for_external_identity(
        session,
        provider=provider,
        external_user_id=external_user_id,
    )
    return [project for project, _binding in bindings]


async def list_projects_for_pm_feishu_user(
    session: AsyncSession,
    *,
    feishu_user_id: str,
) -> list[Project]:
    """Return active projects bound to a Feishu user via project-scoped Keeper pairing."""
    return await list_projects_for_pm_external_identity(
        session,
        provider="feishu",
        external_user_id=feishu_user_id,
    )


async def list_project_pm_bindings_for_external_identity(
    session: AsyncSession,
    *,
    provider: str,
    external_user_id: str,
) -> list[tuple[Project, ProjectPmBinding]]:
    """Return active projects together with their explicit PM binding rows."""
    normalized_provider, normalized_user_id = _normalize_identity_parts(
        provider=provider,
        external_user_id=external_user_id,
    )
    stmt = (
        select(Project, ProjectPmBinding)
        .join(ProjectPmBinding, ProjectPmBinding.project_id == Project.id)
        .where(
            or_(
                and_(
                    ProjectPmBinding.provider == normalized_provider,
                    ProjectPmBinding.external_user_id == normalized_user_id,
                ),
                ProjectPmBinding.feishu_user_id == normalized_user_id if normalized_provider == "feishu" else false(),
            ),
            Project.status == "active",
        )
        .order_by(Project.created_at.desc())
    )
    result = await session.execute(stmt)
    return [(project, binding) for project, binding in result.all()]


async def list_project_pm_bindings_for_feishu_user(
    session: AsyncSession,
    *,
    feishu_user_id: str,
) -> list[tuple[Project, ProjectPmBinding]]:
    """Return active projects together with their explicit PM binding rows."""
    return await list_project_pm_bindings_for_external_identity(
        session,
        provider="feishu",
        external_user_id=feishu_user_id,
    )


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


async def get_group_by_chat_and_app(session: AsyncSession, chat_id: str, app_id: str) -> Group | None:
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


async def get_group_by_chat_id(session: AsyncSession, chat_id: str) -> Group | None:
    """Return the group registered with a given Feishu chat_id, or None.

    Used by the global Feishu bot (platform-level) where a single app_id serves
    all projects. Prefer get_group_by_chat_and_app when app_id is known.
    """
    stmt = select(Group).where(Group.chat_id == chat_id)
    result = await session.execute(stmt)
    return result.scalars().first()


async def get_group_by_chat_and_provider(
    session: AsyncSession,
    *,
    chat_id: str,
    provider: str,
) -> Group | None:
    """Return the group registered for one provider-specific conversation id."""
    stmt = select(Group).where(
        Group.chat_id == chat_id,
        Group.im_platform == provider,
    )
    result = await session.execute(stmt)
    return result.scalars().first()


async def list_channels(session: AsyncSession, project_id: str) -> list[ProjectChannel]:
    """Return all channels configured for a project."""
    stmt = select(ProjectChannel).where(ProjectChannel.project_id == project_id)
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_channel(session: AsyncSession, channel_id: str) -> ProjectChannel | None:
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
    recipe_id: str | None,
    execution_profile_id: str | None,
    target_paths: list[str],
    prompt: str,
    acceptance_criteria: list[str],
    execution_intent: FlatMap | None = None,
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
        recipe_id=recipe_id,
        execution_profile_id=execution_profile_id,
        workspace_path=workspace_path,
        target_paths=target_paths,
        prompt=prompt,
        acceptance_criteria=acceptance_criteria,
        execution_intent=dict(execution_intent or {}),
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
    payload: FlatMap | None = None,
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


async def create_dev_task_checkpoint(
    session: AsyncSession,
    *,
    task_id: str,
    project_id: str,
    phase: str,
    phase_label: str,
    progress_percent: int | None = None,
    payload: FlatMap | None = None,
) -> DevTaskCheckpoint:
    """Create and flush one durable progress checkpoint for a dev task."""
    if progress_percent is not None and not 0 <= progress_percent <= 100:
        raise ValueError("progress_percent must be between 0 and 100.")
    sequence_stmt = select(func.coalesce(func.max(DevTaskCheckpoint.sequence_no), 0)).where(
        DevTaskCheckpoint.task_id == task_id
    )
    result = await session.execute(sequence_stmt)
    next_sequence = int(result.scalar_one()) + 1
    checkpoint = DevTaskCheckpoint(
        task_id=task_id,
        project_id=project_id,
        sequence_no=next_sequence,
        phase=phase,
        phase_label=phase_label,
        progress_percent=progress_percent,
        payload=payload or {},
    )
    session.add(checkpoint)
    await session.flush()
    return checkpoint


async def list_dev_task_checkpoints(
    session: AsyncSession,
    *,
    project_id: str,
    task_id: str,
) -> list[DevTaskCheckpoint]:
    """Return ordered durable progress checkpoints for one dev task."""
    stmt = (
        select(DevTaskCheckpoint)
        .where(
            DevTaskCheckpoint.project_id == project_id,
            DevTaskCheckpoint.task_id == task_id,
        )
        .order_by(DevTaskCheckpoint.sequence_no.asc(), DevTaskCheckpoint.id.asc())
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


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


async def list_dev_tasks(
    session: AsyncSession,
    *,
    project_id: str,
    limit: int = 50,
    status: str | None = None,
) -> list[DevTask]:
    """Return recent dev tasks within one project."""
    stmt = select(DevTask).where(DevTask.project_id == project_id)
    if status is not None:
        stmt = stmt.where(DevTask.status == status)
    stmt = stmt.order_by(DevTask.created_at.desc(), DevTask.id.desc()).limit(limit)
    result = await session.execute(stmt)
    return list(result.scalars().all())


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


async def create_sandbox_run(
    session: AsyncSession,
    *,
    task_id: str,
    project_id: str,
    backend: str,
    backend_run_id: str,
    status: str,
    execution_class: str,
    command_argv: list[str],
    workspace_path: str | None = None,
    scratch_path: str | None = None,
    artifact_root: str | None = None,
    log_root: str | None = None,
    pid: int | None = None,
    result_path: str | None = None,
    pid_path: str | None = None,
    cancel_path: str | None = None,
    last_heartbeat: datetime | None = None,
    started_at: datetime | None = None,
) -> SandboxRun:
    """Create one sandbox run metadata row."""
    row = SandboxRun(
        task_id=task_id,
        project_id=project_id,
        backend=backend,
        backend_run_id=backend_run_id,
        status=status,
        execution_class=execution_class,
        workspace_path=workspace_path,
        scratch_path=scratch_path,
        artifact_root=artifact_root,
        log_root=log_root,
        pid=pid,
        command_argv=command_argv,
        result_path=result_path,
        pid_path=pid_path,
        cancel_path=cancel_path,
        last_heartbeat=last_heartbeat,
        started_at=started_at,
    )
    session.add(row)
    await session.flush()
    return row


async def get_sandbox_run(session: AsyncSession, *, task_id: str) -> SandboxRun | None:
    """Return one sandbox run by dev task id."""
    stmt = select(SandboxRun).where(SandboxRun.task_id == task_id)
    result = await session.execute(stmt)
    return result.scalars().first()


async def create_sandbox_run_attempt(
    session: AsyncSession,
    *,
    task_id: str,
    project_id: str,
    backend: str,
    backend_run_id: str,
    status: str,
    execution_class: str,
    command_argv: list[str],
    workspace_path: str | None = None,
    scratch_path: str | None = None,
    artifact_root: str | None = None,
    log_root: str | None = None,
    pid: int | None = None,
    result_path: str | None = None,
    pid_path: str | None = None,
    cancel_path: str | None = None,
    last_heartbeat: datetime | None = None,
    started_at: datetime | None = None,
) -> SandboxRunAttempt:
    """Create and flush the next runtime attempt for one logical sandbox run."""
    sequence_stmt = select(func.coalesce(func.max(SandboxRunAttempt.attempt_no), 0)).where(
        SandboxRunAttempt.task_id == task_id
    )
    result = await session.execute(sequence_stmt)
    attempt_no = int(result.scalar_one()) + 1
    row = SandboxRunAttempt(
        task_id=task_id,
        project_id=project_id,
        attempt_no=attempt_no,
        backend=backend,
        backend_run_id=backend_run_id,
        status=status,
        execution_class=execution_class,
        workspace_path=workspace_path,
        scratch_path=scratch_path,
        artifact_root=artifact_root,
        log_root=log_root,
        pid=pid,
        command_argv=command_argv,
        result_path=result_path,
        pid_path=pid_path,
        cancel_path=cancel_path,
        last_heartbeat=last_heartbeat,
        started_at=started_at,
    )
    session.add(row)
    await session.flush()
    return row


async def get_latest_sandbox_run_attempt(
    session: AsyncSession,
    *,
    task_id: str,
) -> SandboxRunAttempt | None:
    """Return the newest runtime attempt for one logical dev task."""
    stmt = (
        select(SandboxRunAttempt)
        .where(SandboxRunAttempt.task_id == task_id)
        .order_by(SandboxRunAttempt.attempt_no.desc(), SandboxRunAttempt.id.desc())
    )
    result = await session.execute(stmt)
    return result.scalars().first()


async def list_sandbox_run_attempts(
    session: AsyncSession,
    *,
    project_id: str,
    task_id: str,
) -> list[SandboxRunAttempt]:
    """Return all runtime attempts for one task within a project."""
    stmt = (
        select(SandboxRunAttempt)
        .where(
            SandboxRunAttempt.project_id == project_id,
            SandboxRunAttempt.task_id == task_id,
        )
        .order_by(SandboxRunAttempt.attempt_no.asc(), SandboxRunAttempt.id.asc())
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def update_sandbox_run(
    session: AsyncSession,
    row: SandboxRun,
    *,
    status: str | None = None,
    pid: int | None = None,
    last_heartbeat: datetime | None = None,
    finished_at: datetime | None = None,
) -> SandboxRun:
    """Update mutable sandbox run fields in place."""
    run_row = _as_sandbox_run_mutable_row(row)
    if status is not None:
        run_row.status = status
    if pid is not None:
        run_row.pid = pid
    if last_heartbeat is not None:
        run_row.last_heartbeat = last_heartbeat
    if finished_at is not None:
        run_row.finished_at = finished_at
    await session.flush()
    return row


async def update_sandbox_run_current_metadata(
    session: AsyncSession,
    row: SandboxRun,
    *,
    backend: str,
    backend_run_id: str,
    status: str,
    execution_class: str,
    command_argv: list[str],
    workspace_path: str | None = None,
    scratch_path: str | None = None,
    artifact_root: str | None = None,
    log_root: str | None = None,
    pid: int | None = None,
    result_path: str | None = None,
    pid_path: str | None = None,
    cancel_path: str | None = None,
    last_heartbeat: datetime | None = None,
    started_at: datetime | None = None,
    finished_at: datetime | None = None,
) -> SandboxRun:
    """Replace the current runtime mapping for a resumed logical sandbox run."""
    run_row = _as_sandbox_run_mutable_row(row)
    row.backend = backend
    row.backend_run_id = backend_run_id
    run_row.status = status
    row.execution_class = execution_class
    row.workspace_path = workspace_path
    row.scratch_path = scratch_path
    row.artifact_root = artifact_root
    row.log_root = log_root
    run_row.pid = pid
    row.command_argv = command_argv
    row.result_path = result_path
    row.pid_path = pid_path
    row.cancel_path = cancel_path
    run_row.last_heartbeat = last_heartbeat
    row.started_at = started_at
    run_row.finished_at = finished_at
    await session.flush()
    return row


async def update_sandbox_run_attempt(
    session: AsyncSession,
    row: SandboxRunAttempt,
    *,
    status: str | None = None,
    pid: int | None = None,
    last_heartbeat: datetime | None = None,
    finished_at: datetime | None = None,
) -> SandboxRunAttempt:
    """Update mutable sandbox attempt fields in place."""
    attempt_row = _as_sandbox_run_attempt_mutable_row(row)
    if status is not None:
        attempt_row.status = status
    if pid is not None:
        attempt_row.pid = pid
    if last_heartbeat is not None:
        attempt_row.last_heartbeat = last_heartbeat
    if finished_at is not None:
        attempt_row.finished_at = finished_at
    await session.flush()
    return row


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
    if source.endswith("_group"):
        return SessionPolicy(inactivity_timeout=timedelta(minutes=45), max_messages=80)
    if source in {"web", "web_direct"}:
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
    existing_row = _as_conversation_session_row(existing) if existing is not None else None
    policy = get_session_policy(source)

    rotate_reason: str | None = None
    if existing_row is not None:
        if manual_reset:
            rotate_reason = "manual_reset"
        elif existing_row.message_count >= policy.max_messages:
            rotate_reason = "rotated"
        elif effective_now - existing_row.last_message_at >= policy.inactivity_timeout:
            rotate_reason = "rotated"

    if existing is not None and rotate_reason is None:
        return existing

    if existing_row is not None:
        existing_row.status = rotate_reason or "rotated"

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
    conversation_row = _as_conversation_session_row(conversation)
    message = ConversationMessage(
        id=uuid.uuid4().hex,
        session_id=conversation_row.id,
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
    conversation_row.message_count = conversation_row.message_count + 1
    conversation_row.last_message_at = effective_now
    conversation_row.last_trace_id = trace_id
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
    offset: int = 0,
) -> list[ConversationSession]:
    """Return stored sessions for a project, newest first."""
    stmt = (
        select(ConversationSession)
        .where(ConversationSession.project_id == project_id)
        .order_by(ConversationSession.last_message_at.desc())
        .limit(limit)
        .offset(offset)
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


async def get_conversation_message(
    session: AsyncSession,
    *,
    project_id: str,
    session_id: str,
    message_id: str,
) -> ConversationMessage | None:
    """Return one conversation message by id within a session."""
    stmt = select(ConversationMessage).where(
        ConversationMessage.project_id == project_id,
        ConversationMessage.session_id == session_id,
        ConversationMessage.id == message_id,
    )
    result = await session.execute(stmt)
    return result.scalars().first()


async def list_conversation_message_page(
    session: AsyncSession,
    *,
    project_id: str,
    session_id: str,
    limit: int = 50,
    before_message_id: str | None = None,
) -> ConversationMessagePageRows:
    """Return a latest-first transcript slice while preserving ascending message order."""
    effective_limit = max(1, limit)
    anchor: ConversationMessage | None = None
    if before_message_id is not None:
        anchor = await get_conversation_message(
            session,
            project_id=project_id,
            session_id=session_id,
            message_id=before_message_id,
        )

    stmt = select(ConversationMessage).where(
        ConversationMessage.project_id == project_id,
        ConversationMessage.session_id == session_id,
    )
    if anchor is not None:
        stmt = stmt.where(
            or_(
                ConversationMessage.created_at < anchor.created_at,
                and_(
                    ConversationMessage.created_at == anchor.created_at,
                    ConversationMessage.id < anchor.id,
                ),
            )
        )

    stmt = stmt.order_by(
        ConversationMessage.created_at.desc(),
        ConversationMessage.id.desc(),
    ).limit(effective_limit + 1)
    result = await session.execute(stmt)
    rows = list(result.scalars().all())
    has_more_before = len(rows) > effective_limit
    if has_more_before:
        rows = rows[:effective_limit]
    rows.reverse()
    return ConversationMessagePageRows(messages=rows, has_more_before=has_more_before)


async def get_agent_session_summary(
    session: AsyncSession,
    *,
    project_id: str,
    agent_id: str,
    session_id: str,
) -> AgentSessionSummary | None:
    """Return the latest semantic summary for one agent conversation session."""
    stmt = select(AgentSessionSummary).where(
        AgentSessionSummary.project_id == project_id,
        AgentSessionSummary.agent_id == agent_id,
        AgentSessionSummary.session_id == session_id,
    )
    result = await session.execute(stmt)
    return result.scalars().first()


async def upsert_agent_session_summary(
    session: AsyncSession,
    *,
    project_id: str,
    agent_id: str,
    session_id: str,
    summary_text: str,
    message_count: int,
    refreshed_at: datetime | None = None,
) -> AgentSessionSummary:
    """Create or update the persisted semantic summary for one conversation session."""
    effective_refreshed_at = refreshed_at or _naive_utc_now()
    existing = await get_agent_session_summary(
        session,
        project_id=project_id,
        agent_id=agent_id,
        session_id=session_id,
    )
    if existing is not None:
        existing_row = _as_agent_session_summary_row(existing)
        existing_row.summary_text = summary_text
        existing_row.message_count = message_count
        existing_row.refreshed_at = effective_refreshed_at
        await session.flush()
        return existing

    row = AgentSessionSummary(
        id=uuid.uuid4().hex,
        session_id=session_id,
        project_id=project_id,
        agent_id=agent_id,
        summary_text=summary_text,
        message_count=message_count,
        refreshed_at=effective_refreshed_at,
    )
    session.add(row)
    await session.flush()
    return row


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
    offset: int = 0,
) -> list[AgentRunWithUsage]:
    """Return ordered agent runs for one project."""
    stmt = (
        select(AgentRun)
        .where(AgentRun.project_id == project_id)
        .order_by(AgentRun.started_at.desc())
        .limit(limit)
        .offset(offset)
    )
    if agent_id:
        stmt = stmt.where(AgentRun.agent_id == agent_id)
    if status:
        stmt = stmt.where(AgentRun.status == status)
    result = await session.execute(stmt)
    rows = result.scalars().all()
    return [_to_agent_run_with_usage(row) for row in rows]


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
    return _to_agent_run_with_usage(row)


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


async def get_run_spans(
    session: AsyncSession,
    *,
    project_id: str,
    run_id: str,
) -> list[ExecutionSpan]:
    """Return all spans for a given run_id, scoped to project, ordered by start_time."""
    stmt = (
        select(ExecutionSpan)
        .where(
            ExecutionSpan.project_id == project_id,
            ExecutionSpan.run_id == run_id,
        )
        .order_by(ExecutionSpan.start_time.asc())
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


# ---------------------------------------------------------------------------
# Token usage queries
# ---------------------------------------------------------------------------


@dataclass
class TokenUsageDayRow:
    """Aggregated token consumption for one model on one calendar day (UTC)."""

    date: str  # ISO date string, e.g. "2026-05-26"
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
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    error_count: int = 0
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


@dataclass
class ToolArtifactRecord:
    """Stored oversized tool or skill output linked to one run."""

    id: str
    run_id: str
    trace_id: str
    project_id: str
    agent_id: str
    tool_use_id: str | None
    tool_name: str
    execution_context: str
    execution_name: str
    artifact_class: str
    summary_text: str
    raw_size_chars: int
    content_sha256: str
    metadata: dict[str, object]
    created_at: datetime
    full_content: str | None = None


@dataclass(frozen=True)
class ExtensionAssignmentRecord:
    """One effective extension assignment row used by higher-level lineage code."""

    project_id: str
    extension_id: str
    version: str
    assignment_type: str
    agent_id: str | None
    enabled: bool
    assigned_by: str
    assigned_at: datetime


@dataclass(frozen=True)
class CapabilityBundleAssignmentRecord:
    """One effective capability bundle assignment used by higher-level lineage code."""

    project_id: str
    bundle_id: str
    assignment_type: str
    agent_id: str | None
    assigned_by: str
    assigned_at: datetime


@dataclass
class AgentMemoryEntryRecord:
    """Structured durable-memory fact promoted from runtime activity."""

    id: str
    project_id: str
    agent_id: str
    run_id: str | None
    session_id: str | None
    trace_id: str
    source_event: str
    storage_path: str
    content_text: str
    content_hash: str
    metadata: dict[str, object]
    created_at: datetime


def _to_tool_artifact_record(row: ToolArtifact, *, include_content: bool) -> ToolArtifactRecord:
    artifact = _as_tool_artifact_row(row)
    return ToolArtifactRecord(
        id=artifact.id,
        run_id=artifact.run_id,
        trace_id=artifact.trace_id,
        project_id=artifact.project_id,
        agent_id=artifact.agent_id,
        tool_use_id=artifact.tool_use_id,
        tool_name=artifact.tool_name,
        execution_context=artifact.execution_context,
        execution_name=artifact.execution_name,
        artifact_class=artifact.artifact_class,
        summary_text=artifact.summary_text,
        raw_size_chars=artifact.raw_size_chars,
        content_sha256=artifact.content_sha256,
        metadata=_metadata_dict(artifact.extra),
        created_at=artifact.created_at,
        full_content=artifact.full_content if include_content else None,
    )


def _to_agent_memory_entry_record(row: AgentMemoryEntry) -> AgentMemoryEntryRecord:
    memory_entry = _as_agent_memory_entry_row(row)
    return AgentMemoryEntryRecord(
        id=memory_entry.id,
        project_id=memory_entry.project_id,
        agent_id=memory_entry.agent_id,
        run_id=memory_entry.run_id,
        session_id=memory_entry.session_id,
        trace_id=memory_entry.trace_id,
        source_event=memory_entry.source_event,
        storage_path=memory_entry.storage_path,
        content_text=memory_entry.content_text,
        content_hash=memory_entry.content_hash,
        metadata=_metadata_dict(memory_entry.extra),
        created_at=memory_entry.created_at,
    )


def _normalize_assignment_agent_id(agent_id: str | None) -> str | None:
    if agent_id in {None, ""}:
        return None
    return agent_id


def _to_extension_assignment_record(row: ExtensionAssignment) -> ExtensionAssignmentRecord:
    assignment = _as_extension_assignment_row(row)
    return ExtensionAssignmentRecord(
        project_id=assignment.project_id,
        extension_id=assignment.extension_id,
        version=assignment.version,
        assignment_type=assignment.assignment_type,
        agent_id=_normalize_assignment_agent_id(assignment.agent_id),
        enabled=assignment.enabled,
        assigned_by=assignment.assigned_by,
        assigned_at=assignment.assigned_at,
    )


def _to_capability_bundle_assignment_record(
    row: CapabilityBundleAssignment,
) -> CapabilityBundleAssignmentRecord:
    assignment = _as_capability_bundle_assignment_row(row)
    return CapabilityBundleAssignmentRecord(
        project_id=assignment.project_id,
        bundle_id=assignment.bundle_id,
        assignment_type=assignment.assignment_type,
        agent_id=_normalize_assignment_agent_id(assignment.agent_id),
        assigned_by=assignment.assigned_by,
        assigned_at=assignment.assigned_at,
    )


async def list_tool_artifacts(
    session: AsyncSession,
    *,
    project_id: str,
    run_id: str,
    execution_context: str | None = None,
    tool_use_id: str | None = None,
) -> list[ToolArtifactRecord]:
    """Return stored tool artifacts for one run, oldest first."""
    stmt = (
        select(ToolArtifact)
        .where(
            ToolArtifact.project_id == project_id,
            ToolArtifact.run_id == run_id,
        )
        .order_by(ToolArtifact.created_at.asc(), ToolArtifact.id.asc())
    )
    if execution_context is not None:
        stmt = stmt.where(ToolArtifact.execution_context == execution_context)
    if tool_use_id is not None:
        stmt = stmt.where(ToolArtifact.tool_use_id == tool_use_id)

    result = await session.execute(stmt)
    return [_to_tool_artifact_record(row, include_content=False) for row in result.scalars().all()]


async def get_tool_artifact(
    session: AsyncSession,
    *,
    project_id: str,
    run_id: str,
    artifact_id: str,
) -> ToolArtifactRecord | None:
    """Return one stored artifact for a run."""
    stmt = select(ToolArtifact).where(
        ToolArtifact.project_id == project_id,
        ToolArtifact.run_id == run_id,
        ToolArtifact.id == artifact_id,
    )
    result = await session.execute(stmt)
    row = result.scalars().first()
    if row is None:
        return None
    return _to_tool_artifact_record(row, include_content=True)


async def list_effective_extension_assignments(
    session: AsyncSession,
    *,
    project_id: str,
    agent_id: str | None = None,
) -> list[ExtensionAssignmentRecord]:
    """Return active project/agent extension assignments that apply to one task."""
    filters = [
        ExtensionAssignment.project_id == project_id,
        ExtensionAssignment.enabled.is_(True),
    ]
    if agent_id:
        filters.append(
            or_(
                ExtensionAssignment.assignment_type == "project",
                ((ExtensionAssignment.assignment_type == "agent") & (ExtensionAssignment.agent_id == agent_id)),
            )
        )
    else:
        filters.append(ExtensionAssignment.assignment_type == "project")

    stmt = (
        select(ExtensionAssignment)
        .where(*filters)
        .order_by(
            ExtensionAssignment.assignment_type.asc(),
            ExtensionAssignment.assigned_at.asc(),
            ExtensionAssignment.extension_id.asc(),
        )
    )
    result = await session.execute(stmt)
    scalars = result.scalars()
    if inspect.isawaitable(scalars):
        scalars = await scalars
    rows = scalars.all()
    if inspect.isawaitable(rows):
        rows = await rows
    return [_to_extension_assignment_record(row) for row in rows]


async def list_effective_capability_bundle_assignments(
    session: AsyncSession,
    *,
    project_id: str,
    agent_id: str | None = None,
) -> list[CapabilityBundleAssignmentRecord]:
    """Return project/agent capability bundle assignments that apply to one task."""
    filters = [CapabilityBundleAssignment.project_id == project_id]
    if agent_id:
        filters.append(
            or_(
                CapabilityBundleAssignment.assignment_type == "project",
                (
                    (CapabilityBundleAssignment.assignment_type == "agent")
                    & (CapabilityBundleAssignment.agent_id == agent_id)
                ),
            )
        )
    else:
        filters.append(CapabilityBundleAssignment.assignment_type == "project")

    stmt = (
        select(CapabilityBundleAssignment)
        .where(*filters)
        .order_by(
            CapabilityBundleAssignment.assignment_type.asc(),
            CapabilityBundleAssignment.assigned_at.asc(),
            CapabilityBundleAssignment.bundle_id.asc(),
        )
    )
    result = await session.execute(stmt)
    scalars = result.scalars()
    if inspect.isawaitable(scalars):
        scalars = await scalars
    rows = scalars.all()
    if inspect.isawaitable(rows):
        rows = await rows
    return [_to_capability_bundle_assignment_record(row) for row in rows]


async def list_agent_memory_entries(
    session: AsyncSession,
    *,
    project_id: str,
    agent_id: str | None = None,
    session_id: str | None = None,
    run_id: str | None = None,
    limit: int = 100,
) -> list[AgentMemoryEntryRecord]:
    """Return durable-memory entries newest first for one project."""
    stmt = (
        select(AgentMemoryEntry)
        .where(AgentMemoryEntry.project_id == project_id)
        .order_by(AgentMemoryEntry.created_at.desc(), AgentMemoryEntry.id.desc())
        .limit(limit)
    )
    if agent_id is not None:
        stmt = stmt.where(AgentMemoryEntry.agent_id == agent_id)
    if session_id is not None:
        stmt = stmt.where(AgentMemoryEntry.session_id == session_id)
    if run_id is not None:
        stmt = stmt.where(AgentMemoryEntry.run_id == run_id)

    result = await session.execute(stmt)
    return [_to_agent_memory_entry_record(row) for row in result.scalars().all()]


async def _increment_token_usage_rollup(
    session: AsyncSession,
    *,
    bucket_start: datetime,
    scope_type: str,
    scope_id: str,
    project_id: str,
    agent_id: str | None,
    session_id: str | None,
    model: str,
    input_tokens: int,
    output_tokens: int,
    cache_read_tokens: int,
    cache_write_tokens: int,
    request_count: int,
    error_count: int,
    estimated_cost_usd: Decimal | None,
) -> None:
    stmt = pg_insert(TokenUsageRollup).values(
        bucket_granularity="day",
        bucket_start=bucket_start,
        scope_type=scope_type,
        scope_id=scope_id,
        project_id=project_id,
        agent_id=agent_id,
        session_id=session_id,
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cache_read_tokens=cache_read_tokens,
        cache_write_tokens=cache_write_tokens,
        request_count=request_count,
        error_count=error_count,
        estimated_cost_usd=estimated_cost_usd,
    )
    excluded = stmt.excluded
    stmt = stmt.on_conflict_do_update(
        constraint="uq_token_usage_rollups_bucket_scope_model",
        set_={
            "input_tokens": TokenUsageRollup.input_tokens + excluded.input_tokens,
            "output_tokens": TokenUsageRollup.output_tokens + excluded.output_tokens,
            "cache_read_tokens": TokenUsageRollup.cache_read_tokens + excluded.cache_read_tokens,
            "cache_write_tokens": TokenUsageRollup.cache_write_tokens + excluded.cache_write_tokens,
            "request_count": TokenUsageRollup.request_count + excluded.request_count,
            "error_count": TokenUsageRollup.error_count + excluded.error_count,
            "estimated_cost_usd": func.coalesce(TokenUsageRollup.estimated_cost_usd, 0)
            + func.coalesce(excluded.estimated_cost_usd, 0),
            "updated_at": _naive_utc_now(),
        },
    )
    await session.execute(stmt)


async def _resolve_model_pricing_usd_per_million(
    session: AsyncSession,
    *,
    provider_id: str | None,
    model: str,
) -> tuple[Decimal | None, Decimal | None, Decimal | None, Decimal | None]:
    resolved_provider_id = provider_id or infer_provider_id_for_model(model)
    stmt = select(LLMProviderModel).where(LLMProviderModel.model_id == model)
    if resolved_provider_id is not None:
        stmt = stmt.where(LLMProviderModel.provider_id == resolved_provider_id)
    result = await session.execute(stmt)
    row = result.scalars().first()
    if row is not None:
        row_model = cast(LLMProviderModel, row)
        if row_model.pricing_source == "unconfigured":
            return (None, None, None, None)
        return (
            _optional_decimal(row_model.input_price_usd_per_million),
            _optional_decimal(row_model.output_price_usd_per_million),
            _optional_decimal(row_model.cache_read_price_usd_per_million),
            _optional_decimal(row_model.cache_write_price_usd_per_million),
        )

    default_pricing = default_pricing_for_model(provider_id=resolved_provider_id, model_id=model)
    if default_pricing is None:
        return (None, None, None, None)
    return default_pricing


async def record_llm_usage(
    session: AsyncSession,
    *,
    id: str,
    trace_id: str,
    project_id: str,
    agent_id: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
    provider_id: str | None = None,
    run_id: str | None = None,
    session_id: str | None = None,
    cache_read_tokens: int = 0,
    cache_write_tokens: int = 0,
    created_at: datetime | None = None,
) -> LlmUsage:
    """Insert one llm_usage row and update daily project/agent/session rollups."""
    account_id = await _get_project_account_scope_id(session, project_id=project_id)
    usage = LlmUsage(
        id=id,
        run_id=run_id,
        trace_id=trace_id,
        session_id=session_id,
        project_id=project_id,
        agent_id=agent_id,
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cache_read_tokens=cache_read_tokens,
        cache_write_tokens=cache_write_tokens,
    )
    usage_row = _as_llm_usage_row(usage)
    if created_at is not None:
        usage_row.created_at = created_at
    session.add(usage)
    if created_at is None:
        await session.flush()

    bucket_start = _token_bucket_start(usage_row.created_at)
    (
        input_price_usd_per_million,
        output_price_usd_per_million,
        cache_read_price_usd_per_million,
        cache_write_price_usd_per_million,
    ) = await _resolve_model_pricing_usd_per_million(
        session,
        provider_id=provider_id,
        model=model,
    )
    estimated_cost = estimate_usage_cost_usd(
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cache_read_tokens=cache_read_tokens,
        cache_write_tokens=cache_write_tokens,
        input_price_usd_per_million=input_price_usd_per_million,
        output_price_usd_per_million=output_price_usd_per_million,
        cache_read_price_usd_per_million=cache_read_price_usd_per_million,
        cache_write_price_usd_per_million=cache_write_price_usd_per_million,
    )
    await _increment_token_usage_rollup(
        session,
        bucket_start=bucket_start,
        scope_type="project",
        scope_id=project_id,
        project_id=project_id,
        agent_id=None,
        session_id=None,
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cache_read_tokens=cache_read_tokens,
        cache_write_tokens=cache_write_tokens,
        request_count=1,
        error_count=0,
        estimated_cost_usd=estimated_cost,
    )
    if account_id is not None:
        await _increment_token_usage_rollup(
            session,
            bucket_start=bucket_start,
            scope_type="account",
            scope_id=account_id,
            project_id=_ACCOUNT_ROLLUP_PROJECT_SENTINEL,
            agent_id=None,
            session_id=None,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cache_read_tokens=cache_read_tokens,
            cache_write_tokens=cache_write_tokens,
            request_count=1,
            error_count=0,
            estimated_cost_usd=estimated_cost,
        )
    await _increment_token_usage_rollup(
        session,
        bucket_start=bucket_start,
        scope_type="agent",
        scope_id=agent_id,
        project_id=project_id,
        agent_id=agent_id,
        session_id=session_id,
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cache_read_tokens=cache_read_tokens,
        cache_write_tokens=cache_write_tokens,
        request_count=1,
        error_count=0,
        estimated_cost_usd=estimated_cost,
    )
    if session_id:
        await _increment_token_usage_rollup(
            session,
            bucket_start=bucket_start,
            scope_type="session",
            scope_id=session_id,
            project_id=project_id,
            agent_id=agent_id,
            session_id=session_id,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cache_read_tokens=cache_read_tokens,
            cache_write_tokens=cache_write_tokens,
            request_count=1,
            error_count=0,
            estimated_cost_usd=estimated_cost,
        )
    return usage


async def bind_trace_llm_usage_to_session(
    session: AsyncSession,
    *,
    project_id: str,
    trace_id: str,
    session_id: str,
) -> int:
    """Attach unbound llm_usage rows for one trace to a session and add session rollups."""
    result = await session.execute(
        select(LlmUsage).where(
            LlmUsage.project_id == project_id,
            LlmUsage.trace_id == trace_id,
            LlmUsage.session_id.is_(None),
        )
    )
    rows = list(result.scalars().all())
    if not rows:
        return 0

    for row in rows:
        usage_row = _as_llm_usage_row(row)
        usage_row.session_id = session_id
        (
            input_price_usd_per_million,
            output_price_usd_per_million,
            cache_read_price_usd_per_million,
            cache_write_price_usd_per_million,
        ) = await _resolve_model_pricing_usd_per_million(
            session,
            provider_id=None,
            model=usage_row.model,
        )
        await _increment_token_usage_rollup(
            session,
            bucket_start=_token_bucket_start(usage_row.created_at),
            scope_type="session",
            scope_id=session_id,
            project_id=project_id,
            agent_id=usage_row.agent_id,
            session_id=session_id,
            model=usage_row.model,
            input_tokens=usage_row.input_tokens,
            output_tokens=usage_row.output_tokens,
            cache_read_tokens=usage_row.cache_read_tokens,
            cache_write_tokens=usage_row.cache_write_tokens,
            request_count=1,
            error_count=0,
            estimated_cost_usd=estimate_usage_cost_usd(
                input_tokens=usage_row.input_tokens,
                output_tokens=usage_row.output_tokens,
                cache_read_tokens=usage_row.cache_read_tokens,
                cache_write_tokens=usage_row.cache_write_tokens,
                input_price_usd_per_million=input_price_usd_per_million,
                output_price_usd_per_million=output_price_usd_per_million,
                cache_read_price_usd_per_million=cache_read_price_usd_per_million,
                cache_write_price_usd_per_million=cache_write_price_usd_per_million,
            ),
        )

    await session.execute(
        update(LlmUsage).where(LlmUsage.id.in_([row.id for row in rows])).values(session_id=session_id)
    )
    await session.commit()
    return len(rows)


async def get_token_usage(
    session: AsyncSession, project_id: str, days: int = 7, agent_id: str | None = None
) -> list[TokenUsageDayRow]:
    """Return daily token usage aggregated by model for the last *days* days.

    Results are sorted by date ascending, then model name.
    """
    since = _token_usage_since(days)
    scope_type = "agent" if agent_id else "project"
    stmt = (
        select(
            func.date(TokenUsageRollup.bucket_start).label("date"),
            TokenUsageRollup.model,
            func.sum(TokenUsageRollup.input_tokens).label("input_tokens"),
            func.sum(TokenUsageRollup.output_tokens).label("output_tokens"),
        )
        .where(
            TokenUsageRollup.project_id == project_id,
            TokenUsageRollup.scope_type == scope_type,
            TokenUsageRollup.bucket_start >= since,
        )
        .group_by(func.date(TokenUsageRollup.bucket_start), TokenUsageRollup.model)
        .order_by(func.date(TokenUsageRollup.bucket_start), TokenUsageRollup.model)
    )
    if agent_id:
        stmt = stmt.where(TokenUsageRollup.scope_id == agent_id)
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
            TokenUsageRollup.scope_id.label("scope_id"),
            TokenUsageRollup.model,
            func.sum(TokenUsageRollup.input_tokens).label("input_tokens"),
            func.sum(TokenUsageRollup.output_tokens).label("output_tokens"),
            func.sum(TokenUsageRollup.cache_read_tokens).label("cache_read_tokens"),
            func.sum(TokenUsageRollup.cache_write_tokens).label("cache_write_tokens"),
            func.sum(TokenUsageRollup.request_count).label("request_count"),
            func.sum(TokenUsageRollup.error_count).label("error_count"),
            func.sum(TokenUsageRollup.estimated_cost_usd).label("estimated_cost_usd"),
        )
        .where(
            TokenUsageRollup.project_id == project_id,
            TokenUsageRollup.scope_type == "agent",
            TokenUsageRollup.bucket_start >= since,
        )
        .group_by(TokenUsageRollup.scope_id, TokenUsageRollup.model)
        .order_by(func.sum(TokenUsageRollup.input_tokens + TokenUsageRollup.output_tokens).desc())
    )
    result = await session.execute(stmt)
    return [
        TokenUsageScopeRow(
            scope_id=row.scope_id,
            model=row.model,
            input_tokens=int(row.input_tokens),
            output_tokens=int(row.output_tokens),
            cache_read_tokens=int(row.cache_read_tokens or 0),
            cache_write_tokens=int(row.cache_write_tokens or 0),
            request_count=int(row.request_count),
            error_count=int(row.error_count or 0),
            estimated_cost_usd=float(row.estimated_cost_usd) if row.estimated_cost_usd is not None else None,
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
            TokenUsageRollup.scope_id.label("scope_id"),
            TokenUsageRollup.model,
            func.sum(TokenUsageRollup.input_tokens).label("input_tokens"),
            func.sum(TokenUsageRollup.output_tokens).label("output_tokens"),
            func.sum(TokenUsageRollup.cache_read_tokens).label("cache_read_tokens"),
            func.sum(TokenUsageRollup.cache_write_tokens).label("cache_write_tokens"),
            func.sum(TokenUsageRollup.request_count).label("request_count"),
            func.sum(TokenUsageRollup.error_count).label("error_count"),
            func.sum(TokenUsageRollup.estimated_cost_usd).label("estimated_cost_usd"),
        )
        .where(
            TokenUsageRollup.scope_type == "project",
            TokenUsageRollup.scope_id.in_(project_ids),
            TokenUsageRollup.bucket_start >= since,
        )
        .group_by(TokenUsageRollup.scope_id, TokenUsageRollup.model)
        .order_by(func.sum(TokenUsageRollup.input_tokens + TokenUsageRollup.output_tokens).desc())
    )
    result = await session.execute(stmt)
    return [
        TokenUsageScopeRow(
            scope_id=row.scope_id,
            model=row.model,
            input_tokens=int(row.input_tokens),
            output_tokens=int(row.output_tokens),
            cache_read_tokens=int(row.cache_read_tokens or 0),
            cache_write_tokens=int(row.cache_write_tokens or 0),
            request_count=int(row.request_count),
            error_count=int(row.error_count or 0),
            estimated_cost_usd=float(row.estimated_cost_usd) if row.estimated_cost_usd is not None else None,
        )
        for row in result
    ]


async def get_session_token_usage_summary(
    session: AsyncSession, project_id: str, days: int = 7
) -> list[TokenUsageScopeRow]:
    """Return token usage aggregated by session_id and model for a project."""
    since = _token_usage_since(days)
    stmt = (
        select(
            TokenUsageRollup.scope_id.label("scope_id"),
            TokenUsageRollup.model,
            func.sum(TokenUsageRollup.input_tokens).label("input_tokens"),
            func.sum(TokenUsageRollup.output_tokens).label("output_tokens"),
            func.sum(TokenUsageRollup.cache_read_tokens).label("cache_read_tokens"),
            func.sum(TokenUsageRollup.cache_write_tokens).label("cache_write_tokens"),
            func.sum(TokenUsageRollup.request_count).label("request_count"),
            func.sum(TokenUsageRollup.error_count).label("error_count"),
            func.sum(TokenUsageRollup.estimated_cost_usd).label("estimated_cost_usd"),
        )
        .where(
            TokenUsageRollup.project_id == project_id,
            TokenUsageRollup.scope_type == "session",
            TokenUsageRollup.bucket_start >= since,
        )
        .group_by(TokenUsageRollup.scope_id, TokenUsageRollup.model)
        .order_by(func.sum(TokenUsageRollup.input_tokens + TokenUsageRollup.output_tokens).desc())
    )
    result = await session.execute(stmt)
    return [
        TokenUsageScopeRow(
            scope_id=row.scope_id,
            model=row.model,
            input_tokens=int(row.input_tokens),
            output_tokens=int(row.output_tokens),
            cache_read_tokens=int(row.cache_read_tokens or 0),
            cache_write_tokens=int(row.cache_write_tokens or 0),
            request_count=int(row.request_count),
            error_count=int(row.error_count or 0),
            estimated_cost_usd=float(row.estimated_cost_usd) if row.estimated_cost_usd is not None else None,
        )
        for row in result
    ]


async def get_account_token_usage(
    session: AsyncSession, account_ids: list[str], days: int = 7
) -> list[TokenUsageDayRow]:
    """Return daily token usage aggregated by model across one or more PM accounts."""
    if not account_ids:
        return []

    since = _token_usage_since(days)
    stmt = (
        select(
            func.date(TokenUsageRollup.bucket_start).label("date"),
            TokenUsageRollup.model,
            func.sum(TokenUsageRollup.input_tokens).label("input_tokens"),
            func.sum(TokenUsageRollup.output_tokens).label("output_tokens"),
        )
        .where(
            TokenUsageRollup.scope_type == "account",
            TokenUsageRollup.scope_id.in_(account_ids),
            TokenUsageRollup.bucket_start >= since,
        )
        .group_by(func.date(TokenUsageRollup.bucket_start), TokenUsageRollup.model)
        .order_by(func.date(TokenUsageRollup.bucket_start), TokenUsageRollup.model)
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
    message_source_id: str,
    provider: str = "feishu",
    source: str | None = None,
    chat_id: str,
    sender_id: str | None,
    sender_name: str | None,
    text: str,
    is_private: bool,
    role: str,
    project_id: str,
    group_id: str | None,
) -> MessageInbox | None:
    """Insert a new inbox row and return it, or None on duplicate provider/message id."""
    normalized_provider = provider.strip() or "feishu"
    normalized_message_source_id = message_source_id.strip()
    if not normalized_message_source_id:
        raise ValueError("message_source_id must not be empty.")
    row = MessageInbox(
        feishu_message_id=normalized_message_source_id if normalized_provider == "feishu" else None,
        provider=normalized_provider,
        source=source.strip() if isinstance(source, str) and source.strip() else None,
        message_source_id=normalized_message_source_id,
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


async def mark_inbox_failed(session: AsyncSession, inbox_id: int, error_message: str) -> None:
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


async def get_pending_inbox_messages(session: AsyncSession, max_age_hours: int = 24) -> list[MessageInbox]:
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


async def list_traces(session: AsyncSession, project_id: str, days: int = 7, limit: int = 50) -> list[TraceListRow]:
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
    return [_to_trace_list_row(row) for row in result.scalars().all()]


async def get_trace_spans(session: AsyncSession, project_id: str, trace_id: str) -> list[ExecutionSpan]:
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
