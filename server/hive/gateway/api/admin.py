"""Admin API endpoints for Dashboard.

Platform management endpoints - only accessible to admin users.
"""

from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta
from math import ceil
from typing import TYPE_CHECKING

import structlog
from fastapi import APIRouter, Depends, HTTPException
from packages.shared.api_types import (
    AddUserRequest,
    AddUserResponse,
    AgentRunDetail,
    AgentRunEventItem,
    AgentRunListItem,
    AIModelCatalogEntry,
    AIProviderCatalogResponse,
    AIProviderCatalogUpdateRequest,
    AIProviderEntry,
    AIProviderSecretWriteRequest,
    AuthorizedUser,
    ChangeRecord,
    CreateInviteCodeRequest,
    InviteCodeInfo,
    MessageResponse,
    PlatformAISettings,
    QueenMonitorStatus,
    ReissueActivationResponse,
    ResetPasswordRequest,
    SpanDetail,
    UpdateUserFeishuBindingRequest,
)
from sqlalchemy import select

from hive.agent.ai_settings import get_platform_ai_settings, upsert_platform_ai_settings
from hive.agent.config import QUEEN_AGENT_ID, QUEEN_PROJECT_ID
from hive.agent.provider_catalog import (
    build_default_provider_catalog,
    get_platform_provider_catalog,
    provider_catalog_to_model_catalog,
    provider_catalog_to_response,
    upsert_platform_provider_catalog,
)
from hive.db.models import AgentChange, AgentRun, InviteCode, LLMProviderCatalog, PlatformAuthorizedUser
from hive.db.queries import (
    ExternalIdentityConflictError,
    bind_authorized_user_external_identity,
    get_agent_run,
    get_run_spans,
    get_trace_spans,
    list_agent_run_events,
    list_agent_runs,
)
from hive.errors import ConfigError
from hive.gateway.api.projects import _extract_change_links
from hive.gateway.crypto import encrypt_secret
from hive.gateway.password import hash_password
from hive.gateway.provider_secrets import apply_live_provider_binding_state, provider_requires_secret

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = structlog.get_logger("hive.gateway.api.admin")

router = APIRouter(prefix="/api/admin", tags=["admin"], redirect_slashes=False)


def _serialize_authorized_user(user: PlatformAuthorizedUser) -> AuthorizedUser:
    return AuthorizedUser(
        username=user.username,
        name=user.name,
        role=user.role,
        status=user.status,
        activation_expires_at=user.activation_expires_at,
        feishu_user_id=user.feishu_user_id,
        invited_by=user.invited_by,
        created_at=user.created_at,
    )


# Dependency injection placeholders (will be set by app.py)
async def get_current_user():
    """Get current authenticated user from session."""
    raise NotImplementedError("Must be overridden by app.py")


async def get_db_session() -> AsyncSession:
    """Get database session."""
    raise NotImplementedError("Must be overridden by app.py")


def get_pool():
    """Get the AgentPool instance."""
    raise NotImplementedError("Must be overridden by main.py")


def get_dashboard_base_url() -> str:
    """Get dashboard base URL for activation links."""
    raise NotImplementedError("Must be overridden by app.py")


def get_encryption_key() -> str:
    """Get the secret key used for encrypting stored provider credentials."""
    raise NotImplementedError("Must be overridden by app.py")


def get_credential_proxy():
    """Get the gateway credential proxy for env-backed provider checks."""
    raise NotImplementedError("Must be overridden by app.py")


def require_admin(current_user: dict = Depends(get_current_user)):
    """Require admin role."""
    if current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return current_user


@router.get("/ai/models", response_model=list[AIModelCatalogEntry])
async def list_ai_models(
    _admin: dict = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
):
    """Return the approved model catalog exposed to admin-managed AI profiles."""
    catalog = await get_platform_provider_catalog(session)
    return provider_catalog_to_model_catalog(catalog)


@router.get("/ai/providers", response_model=AIProviderCatalogResponse)
async def list_ai_providers(
    _admin: dict = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
    credential_proxy=Depends(get_credential_proxy),
    encryption_key: str = Depends(get_encryption_key),
):
    """Return the admin-managed provider catalog."""
    catalog = await get_platform_provider_catalog(session)
    return provider_catalog_to_response(
        apply_live_provider_binding_state(
            catalog,
            credential_proxy=credential_proxy,
            encryption_key=encryption_key,
        )
    )


@router.put("/ai/providers", response_model=AIProviderCatalogResponse)
async def update_ai_providers(
    request: AIProviderCatalogUpdateRequest,
    admin: dict = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
    credential_proxy=Depends(get_credential_proxy),
    encryption_key: str = Depends(get_encryption_key),
):
    """Persist the admin-managed provider catalog snapshot."""
    try:
        catalog = await upsert_platform_provider_catalog(
            session,
            request,
            updated_by=admin["user_id"],
        )
    except ConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    response = provider_catalog_to_response(
        apply_live_provider_binding_state(
            catalog,
            credential_proxy=credential_proxy,
            encryption_key=encryption_key,
        )
    )
    session.add(
        AgentChange(
            project_id=None,
            agent_id="gateway:admin-ai-providers",
            change_type="config_update",
            description="Updated platform AI providers",
            diff_content=_serialize_provider_catalog_diff(response, updated_by=admin["user_id"]),
            triggered_by="system",
            approved_by=admin["user_id"],
            status="applied",
        )
    )
    await session.commit()
    return response


@router.put("/ai/providers/{provider_id}/secret", response_model=AIProviderEntry)
async def set_ai_provider_secret(
    provider_id: str,
    request: AIProviderSecretWriteRequest,
    admin: dict = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
    credential_proxy=Depends(get_credential_proxy),
    encryption_key: str = Depends(get_encryption_key),
):
    """Encrypt and store one gateway-managed provider secret without echoing it back."""
    provider_row = await _get_or_create_provider_row(session, provider_id)
    provider_row.api_key_secret_enc = encrypt_secret(request.secret, encryption_key)
    provider_row.secret_last_rotated_at = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
    provider_row.secret_last_rotated_by = admin["user_id"]
    provider_row.secret_binding_mode = "gateway_managed"
    provider_row.secret_binding_status = "configured"
    provider_row.secret_binding_error = None
    provider_row.secret_last_checked_at = provider_row.secret_last_rotated_at
    provider_row.updated_by = admin["user_id"]
    await session.flush()

    response_entry = await _build_provider_response_entry(
        session,
        provider_id,
        credential_proxy=credential_proxy,
        encryption_key=encryption_key,
    )
    session.add(
        AgentChange(
            project_id=None,
            agent_id=f"gateway:admin-ai-provider-secret:{provider_id}",
            change_type="config_update",
            description=f"Rotated provider secret for {provider_id}",
            diff_content=_serialize_provider_secret_diff(
                provider_id=provider_id,
                action="rotated",
                updated_by=admin["user_id"],
            ),
            triggered_by="system",
            approved_by=admin["user_id"],
            status="applied",
        )
    )
    await session.commit()
    logger.info(
        "admin.ai_provider_secret_rotated",
        provider_id=provider_id,
        updated_by=admin["user_id"],
    )
    return response_entry


@router.delete("/ai/providers/{provider_id}/secret", response_model=AIProviderEntry)
async def clear_ai_provider_secret(
    provider_id: str,
    admin: dict = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
    credential_proxy=Depends(get_credential_proxy),
    encryption_key: str = Depends(get_encryption_key),
):
    """Delete the stored provider secret and fall back to env/runtime status."""
    provider_row = await _get_or_create_provider_row(session, provider_id)
    provider_row.api_key_secret_enc = None
    provider_row.secret_last_rotated_at = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
    provider_row.secret_last_rotated_by = admin["user_id"]
    provider_row.secret_binding_mode = "env" if provider_requires_secret(provider_id) else "runtime"
    provider_row.secret_binding_status = "unknown"
    provider_row.secret_binding_error = None
    provider_row.secret_last_checked_at = provider_row.secret_last_rotated_at
    provider_row.updated_by = admin["user_id"]
    await session.flush()

    response_entry = await _build_provider_response_entry(
        session,
        provider_id,
        credential_proxy=credential_proxy,
        encryption_key=encryption_key,
    )
    provider_row.secret_binding_mode = response_entry.secret_binding_mode
    provider_row.secret_binding_status = response_entry.secret_binding_status
    provider_row.secret_binding_error = None
    provider_row.secret_last_checked_at = response_entry.secret_last_checked_at
    session.add(
        AgentChange(
            project_id=None,
            agent_id=f"gateway:admin-ai-provider-secret:{provider_id}",
            change_type="config_update",
            description=f"Cleared provider secret for {provider_id}",
            diff_content=_serialize_provider_secret_diff(
                provider_id=provider_id,
                action="cleared",
                updated_by=admin["user_id"],
            ),
            triggered_by="system",
            approved_by=admin["user_id"],
            status="applied",
        )
    )
    await session.commit()
    logger.info(
        "admin.ai_provider_secret_cleared",
        provider_id=provider_id,
        updated_by=admin["user_id"],
    )
    return response_entry


@router.get("/ai/settings", response_model=PlatformAISettings)
async def get_ai_settings(
    _admin: dict = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
):
    """Return the effective platform AI settings."""
    return await get_platform_ai_settings(session)


@router.put("/ai/settings", response_model=PlatformAISettings)
async def update_ai_settings(
    request: PlatformAISettings,
    admin: dict = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
):
    """Persist platform AI profiles and inheritance defaults."""
    try:
        row = await upsert_platform_ai_settings(
            session,
            request,
            updated_by=admin["user_id"],
        )
    except ConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    session.add(
        AgentChange(
            project_id=None,
            agent_id="gateway:admin-ai-settings",
            change_type="config_update",
            description="Updated platform AI settings",
            diff_content=(
                f"scope=platform_ai_settings\ndefault_profile={request.default_profile}\nupdated_by={admin['user_id']}"
            ),
            triggered_by="system",
            approved_by=admin["user_id"],
            status="applied",
        )
    )
    await session.commit()
    await session.refresh(row)
    return await get_platform_ai_settings(session)


def _serialize_change(change) -> ChangeRecord:
    related_run_id, related_trace_id = _extract_change_links(change.diff_content)
    proposal_metadata = _serialize_optional_json_map(getattr(change, "proposal_metadata", None))
    return ChangeRecord(
        change_id=str(change.id),
        project_id=change.project_id,
        agent_id=change.agent_id,
        change_type=change.change_type,
        description=change.description or "",
        triggered_by=change.triggered_by or "system",
        status=change.status or "applied",
        diff_content=change.diff_content,
        proposal_risk_level=_serialize_proposal_risk_level(getattr(change, "proposal_risk_level", None)),
        proposal_auto_apply=_serialize_optional_bool(getattr(change, "proposal_auto_apply", None)),
        proposal_application_safe=_serialize_optional_bool(getattr(change, "proposal_application_safe", None)),
        proposal_metadata=proposal_metadata,
        shadow_test_result=_serialize_optional_json_map(getattr(change, "shadow_test_result", None)),
        related_run_id=related_run_id,
        related_trace_id=related_trace_id,
        created_at=change.created_at,
        applied_at=_serialize_applied_at(proposal_metadata),
    )


def _serialize_proposal_risk_level(value: object) -> str | None:
    if value in {"low", "medium", "high"}:
        return str(value)
    return None


def _serialize_optional_bool(value: object) -> bool | None:
    return value if isinstance(value, bool) else None


def _serialize_optional_json_map(value: object) -> dict[str, object] | None:
    return value if isinstance(value, dict) else None


def _serialize_applied_at(value: object) -> datetime | None:
    if not isinstance(value, dict):
        return None
    application = value.get("application")
    if not isinstance(application, dict):
        return None
    applied_at = application.get("applied_at")
    if not isinstance(applied_at, str) or not applied_at:
        return None
    try:
        return datetime.fromisoformat(applied_at)
    except ValueError:
        return None


def _next_queen_run(now: datetime) -> datetime:
    candidate = now.replace(minute=7, second=0, microsecond=0)
    if candidate <= now:
        candidate += timedelta(hours=1)
    return candidate


def _derive_queen_status(
    *,
    latest_run_status: str | None,
    latest_started_at: datetime | None,
    latest_finished_at: datetime | None,
    now: datetime,
) -> str:
    if latest_started_at is None:
        return "never_run"
    if latest_run_status == "running":
        if now - latest_started_at > timedelta(minutes=15):
            return "delayed"
        return "running"
    if latest_run_status == "failed":
        return "failed"
    if latest_finished_at is None:
        return "delayed"
    return "healthy" if now - latest_started_at <= timedelta(minutes=90) else "delayed"


def _serialize_provider_catalog_diff(
    response: AIProviderCatalogResponse,
    *,
    updated_by: str,
) -> str:
    lines = [
        "scope=platform_ai_providers",
        f"updated_by={updated_by}",
    ]
    for provider in response.providers:
        enabled_models = ",".join(
            sorted(model.model_id for model in provider.models if model.enabled)
        ) or "-"
        lines.append(
            f"{provider.provider_id}|enabled={provider.enabled}|"
            f"base_url_override={provider.base_url_override or '-'}|models={enabled_models}"
        )
    return "\n".join(lines)


def _serialize_provider_secret_diff(
    *,
    provider_id: str,
    action: str,
    updated_by: str,
) -> str:
    return "\n".join(
        [
            "scope=platform_ai_provider_secret",
            f"provider_id={provider_id}",
            f"action={action}",
            "secret=********",
            f"updated_by={updated_by}",
        ]
    )


async def _get_or_create_provider_row(session: AsyncSession, provider_id: str) -> LLMProviderCatalog:
    default_catalog = {entry.provider_id: entry for entry in build_default_provider_catalog()}
    default_entry = default_catalog.get(provider_id)
    if default_entry is None:
        raise HTTPException(status_code=404, detail=f"Unknown provider: {provider_id}")

    provider_row = await session.get(LLMProviderCatalog, provider_id)
    if provider_row is None:
        provider_row = LLMProviderCatalog(
            provider_id=provider_id,
            adapter_type=default_entry.adapter_type,
            enabled=default_entry.enabled,
            display_name=default_entry.display_name,
            base_url_override=default_entry.base_url_override,
            secret_binding_mode=default_entry.secret_binding_mode,
            secret_binding_status=default_entry.secret_binding_status,
        )
        session.add(provider_row)
    return provider_row


async def _build_provider_response_entry(
    session: AsyncSession,
    provider_id: str,
    *,
    credential_proxy,
    encryption_key: str,
) -> AIProviderEntry:
    catalog = await get_platform_provider_catalog(session)
    hydrated = apply_live_provider_binding_state(
        catalog,
        credential_proxy=credential_proxy,
        encryption_key=encryption_key,
    )
    response = provider_catalog_to_response(hydrated)
    for provider in response.providers:
        if provider.provider_id == provider_id:
            return provider
    raise HTTPException(status_code=404, detail=f"Unknown provider: {provider_id}")


def _count_consecutive_healthy_runs(runs: list) -> int:
    streak = 0
    for run in runs:
        if run.status != "completed":
            break
        streak += 1
    return streak


def _count_missed_runs_last_24h(runs: list, *, now: datetime) -> int:
    bucketed_hours: set[datetime] = set()
    cutoff = now - timedelta(hours=24)
    for run in runs:
        started_at = getattr(run, "started_at", None)
        if started_at is None or started_at < cutoff:
            continue
        hour_bucket = started_at.replace(minute=0, second=0, microsecond=0)
        bucketed_hours.add(hour_bucket)

    expected_hours = {
        (now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=offset)) for offset in range(24)
    }
    return len(expected_hours - bucketed_hours)


@router.get("/users", response_model=list[AuthorizedUser])
async def list_users(
    _admin: dict = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
):
    """Get list of all authorized users."""
    stmt = select(PlatformAuthorizedUser).order_by(PlatformAuthorizedUser.created_at.desc())
    result = await session.execute(stmt)
    users = result.scalars().all()

    return [_serialize_authorized_user(user) for user in users]


@router.post("/users", response_model=AddUserResponse)
async def add_user(
    request: AddUserRequest,
    admin: dict = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
    dashboard_base_url: str = Depends(get_dashboard_base_url),
):
    """Add a new authorized user with username and password."""
    if request.role == "admin":
        raise HTTPException(status_code=400, detail="Cannot create additional admin users")

    normalized_username = request.username.strip()
    if len(normalized_username) < 3:
        raise HTTPException(status_code=422, detail="Username must be at least 3 characters")

    # Check if user already exists
    stmt = select(PlatformAuthorizedUser).where(PlatformAuthorizedUser.username == normalized_username)
    result = await session.execute(stmt)
    existing = result.scalars().first()

    if existing:
        raise HTTPException(status_code=400, detail="Username already exists")

    activation_url: str | None = None
    if request.activation_mode == "active":
        if not request.password:
            raise HTTPException(
                status_code=400,
                detail="Password is required when creating an active account",
            )
        user = PlatformAuthorizedUser(
            username=normalized_username,
            password_hash=hash_password(request.password),
            role=request.role,
            status="active",
            invited_by=admin["user_id"],
        )
    else:
        activation_token = secrets.token_urlsafe(24)
        activation_expires_at = datetime.now(UTC).replace(tzinfo=None, microsecond=0) + timedelta(hours=24)
        user = PlatformAuthorizedUser(
            username=normalized_username,
            password_hash=hash_password(secrets.token_urlsafe(24)),
            role=request.role,
            status="pending_activation",
            activation_token=activation_token,
            activation_expires_at=activation_expires_at,
            invited_by=admin["user_id"],
        )
        activation_url = f"{dashboard_base_url.rstrip('/')}/activate?token={activation_token}"

    session.add(user)
    await session.commit()
    await session.refresh(user)

    logger.info(
        "admin.user_added",
        username=normalized_username,
        role=request.role,
        status=user.status,
    )

    return AddUserResponse(
        user=_serialize_authorized_user(user),
        activation_url=activation_url,
    )


@router.post("/users/{username}/reissue-activation", response_model=ReissueActivationResponse)
async def reissue_user_activation(
    username: str,
    admin: dict = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
    dashboard_base_url: str = Depends(get_dashboard_base_url),
):
    """Generate a fresh activation link for a pending user."""
    result = await session.execute(select(PlatformAuthorizedUser).where(PlatformAuthorizedUser.username == username))
    db_user = result.scalars().first()
    if db_user is None:
        raise HTTPException(status_code=404, detail="User not found")
    if db_user.status != "pending_activation":
        raise HTTPException(
            status_code=409,
            detail="Only pending-activation users can receive a new activation link",
        )

    db_user.activation_token = secrets.token_urlsafe(24)
    db_user.activation_expires_at = datetime.now(UTC).replace(tzinfo=None, microsecond=0) + timedelta(hours=24)
    await session.commit()
    await session.refresh(db_user)

    activation_url = f"{dashboard_base_url.rstrip('/')}/activate?token={db_user.activation_token}"
    logger.info(
        "admin.user_activation_reissued",
        username=username,
        by=admin["user_id"],
        expires_at=db_user.activation_expires_at,
    )

    return ReissueActivationResponse(
        user=_serialize_authorized_user(db_user),
        activation_url=activation_url,
    )


@router.patch("/users/{username}/feishu-binding", response_model=AuthorizedUser)
async def update_user_feishu_binding(
    username: str,
    request: UpdateUserFeishuBindingRequest,
    admin: dict = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
):
    """Set or clear the Feishu user binding for a platform user."""
    result = await session.execute(select(PlatformAuthorizedUser).where(PlatformAuthorizedUser.username == username))
    db_user = result.scalars().first()
    if db_user is None:
        raise HTTPException(status_code=404, detail="User not found")

    normalized_feishu_user_id = request.feishu_user_id.strip() if request.feishu_user_id else None
    if normalized_feishu_user_id:
        try:
            await bind_authorized_user_external_identity(
                session,
                user=db_user,
                provider="feishu",
                external_user_id=normalized_feishu_user_id,
            )
        except ExternalIdentityConflictError:
            raise HTTPException(status_code=409, detail="Feishu user ID is already bound to another account")
        db_user.feishu_user_id = normalized_feishu_user_id
    else:
        db_user.feishu_user_id = None
        db_user.external_identity_provider = None
        db_user.external_user_id = None
    await session.commit()
    await session.refresh(db_user)

    logger.info(
        "admin.user_feishu_binding_updated",
        username=username,
        feishu_user_id=normalized_feishu_user_id,
        by=admin["user_id"],
    )

    return AuthorizedUser(
        username=db_user.username,
        name=db_user.name,
        role=db_user.role,
        status=db_user.status,
        activation_expires_at=db_user.activation_expires_at,
        feishu_user_id=db_user.feishu_user_id,
        invited_by=db_user.invited_by,
        created_at=db_user.created_at,
    )


@router.post("/users/{username}/reset-password", response_model=MessageResponse)
async def reset_user_password(
    username: str,
    request: ResetPasswordRequest,
    admin: dict = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
):
    """Reset another user's password (admin only, no current password required)."""
    result = await session.execute(select(PlatformAuthorizedUser).where(PlatformAuthorizedUser.username == username))
    db_user = result.scalars().first()
    if db_user is None:
        raise HTTPException(status_code=404, detail="User not found")

    db_user.password_hash = hash_password(request.new_password)
    await session.commit()

    logger.info(
        "admin.password_reset",
        target=username,
        by=admin["user_id"],
    )
    return {"message": f"Password reset for {username}"}


@router.get("/invite-codes", response_model=list[InviteCodeInfo])
async def list_invite_codes(
    _admin: dict = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
):
    """Get list of all invite codes."""
    stmt = select(InviteCode).order_by(InviteCode.created_at.desc())
    result = await session.execute(stmt)
    codes = result.scalars().all()

    now = datetime.now(UTC).replace(tzinfo=None)

    return [
        InviteCodeInfo(
            code=code.code,
            created_by=code.created_by,
            used_by=code.used_by,
            used_at=code.used_at,
            expires_at=code.expires_at,
            status="used" if code.used_by else ("expired" if code.expires_at < now else "active"),
        )
        for code in codes
    ]


@router.post("/invite-codes", response_model=InviteCodeInfo)
async def create_invite_code(
    request: CreateInviteCodeRequest,
    admin: dict = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
):
    """Generate a new invite code."""
    code = secrets.token_urlsafe(16)[:12].upper()
    expires_at = datetime.now(UTC).replace(tzinfo=None) + timedelta(hours=request.expires_in_hours)

    invite = InviteCode(
        code=code,
        created_by=admin["user_id"],
        expires_at=expires_at,
    )
    session.add(invite)
    await session.commit()
    await session.refresh(invite)

    logger.info("admin.invite_code_created", code=code, expires_at=expires_at)

    return InviteCodeInfo(
        code=invite.code,
        created_by=invite.created_by,
        used_by=None,
        used_at=None,
        expires_at=invite.expires_at,
        status="active",
    )


@router.get("/platform/queen/status", response_model=QueenMonitorStatus)
async def get_queen_monitor_status(
    _admin: dict = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
    pool=Depends(get_pool),
):
    """Return the current admin-facing Queen status summary."""
    now = datetime.now(UTC).replace(tzinfo=None)
    runs = await list_agent_runs(
        session,
        project_id=QUEEN_PROJECT_ID,
        agent_id=QUEEN_AGENT_ID,
        limit=24,
    )
    latest_run = runs[0] if runs else None
    success_result = await session.execute(
        select(AgentRun)
        .where(
            AgentRun.project_id == QUEEN_PROJECT_ID,
            AgentRun.agent_id == QUEEN_AGENT_ID,
            AgentRun.status == "completed",
        )
        .order_by(AgentRun.started_at.desc())
        .limit(1)
    )
    last_success = success_result.scalars().first()

    active_agents = await pool.list_agents() if pool is not None else []
    silent_agents = [agent for agent in active_agents if int(agent.get("idle_seconds", 0)) > 30 * 60]
    silent_keepers = [agent for agent in silent_agents if agent.get("role") == "keeper"]

    anomaly_since = latest_run.started_at if latest_run is not None else now - timedelta(hours=24)
    change_result = await session.execute(
        select(AgentChange)
        .where(
            AgentChange.project_id.is_(None),
            AgentChange.agent_id == QUEEN_AGENT_ID,
            AgentChange.created_at >= anomaly_since,
        )
        .order_by(AgentChange.created_at.desc())
    )
    recent_changes = list(change_result.scalars().all())
    restart_actions = [change for change in recent_changes if "restart_keeper" in (change.diff_content or "")]
    failed_runs_last_12 = sum(1 for run in runs[:12] if run.status == "failed")
    consecutive_healthy_runs = _count_consecutive_healthy_runs(runs)
    last_non_healthy = next((run for run in runs if run.status != "completed"), None)
    last_failed = next((run for run in runs if run.status == "failed"), None)
    current_status = _derive_queen_status(
        latest_run_status=latest_run.status if latest_run is not None else None,
        latest_started_at=latest_run.started_at if latest_run is not None else None,
        latest_finished_at=latest_run.finished_at if latest_run is not None else None,
        now=now,
    )
    last_delayed_by_minutes = None
    if current_status == "delayed":
        next_run_at = _next_queen_run(now - timedelta(hours=1))
        overdue_minutes = int(max(0, ceil((now - next_run_at).total_seconds() / 60)))
        last_delayed_by_minutes = overdue_minutes
    missed_runs_last_24h = _count_missed_runs_last_24h(runs, now=now)

    return QueenMonitorStatus(
        agent_id=QUEEN_AGENT_ID,
        current_status=current_status,
        loaded_in_pool=any(agent.get("agent_id") == QUEEN_AGENT_ID for agent in active_agents),
        active_agent_count=len(active_agents),
        silent_agent_count=len(silent_agents),
        silent_keeper_count=len(silent_keepers),
        anomalies_in_latest_window=len(recent_changes),
        restart_actions_in_latest_window=len(restart_actions),
        last_heartbeat_at=latest_run.started_at if latest_run is not None else None,
        last_finished_at=latest_run.finished_at if latest_run is not None else None,
        last_success_at=last_success.started_at if last_success is not None else None,
        next_scheduled_run_at=_next_queen_run(now),
        last_duration_ms=latest_run.duration_ms if latest_run is not None else None,
        latest_trace_id=latest_run.trace_id if latest_run is not None else None,
        latest_error_message=latest_run.error_message if latest_run is not None else None,
        failed_runs_last_12=failed_runs_last_12,
        consecutive_healthy_runs=consecutive_healthy_runs,
        last_non_healthy_at=last_non_healthy.started_at if last_non_healthy is not None else None,
        last_failed_at=last_failed.started_at if last_failed is not None else None,
        last_delayed_by_minutes=last_delayed_by_minutes,
        missed_runs_last_24h=missed_runs_last_24h,
    )


@router.get("/platform/queen/runs", response_model=list[AgentRunListItem])
async def list_queen_runs(
    limit: int = 10,
    _admin: dict = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
):
    """Return recent Queen heartbeat runs for the admin monitor."""
    runs = await list_agent_runs(
        session,
        project_id=QUEEN_PROJECT_ID,
        agent_id=QUEEN_AGENT_ID,
        limit=limit,
    )
    return [
        AgentRunListItem(
            run_id=run.id,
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
            started_at=run.started_at,
            finished_at=run.finished_at,
        )
        for run in runs
    ]


@router.get("/platform/queen/runs/{run_id}", response_model=AgentRunDetail)
async def get_queen_run_detail(
    run_id: str,
    _admin: dict = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
):
    """Return one detailed Queen heartbeat run with events and spans."""
    run = await get_agent_run(session, project_id=QUEEN_PROJECT_ID, run_id=run_id)
    if run is None or run.agent_id != QUEEN_AGENT_ID:
        raise HTTPException(status_code=404, detail="Queen run not found")

    events = await list_agent_run_events(session, project_id=QUEEN_PROJECT_ID, run_id=run_id)
    span_rows = await get_run_spans(session, project_id=QUEEN_PROJECT_ID, run_id=run_id)
    if run.trace_id and (not span_rows or any(getattr(span, "run_id", run_id) != run.id for span in span_rows)):
        span_rows = await get_trace_spans(session, project_id=QUEEN_PROJECT_ID, trace_id=run.trace_id)

    return AgentRunDetail(
        run_id=run.id,
        trace_id=run.trace_id or None,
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
        started_at=run.started_at,
        finished_at=run.finished_at,
        error_message=run.error_message,
        events=[
            AgentRunEventItem(
                sequence_no=int(event.sequence_no),
                category=event.category,
                event_type=event.event_type,
                payload=event.payload or {},
                created_at=event.created_at,
            )
            for event in events
        ],
        spans=[
            SpanDetail(
                span_id=str(span.span_id),
                parent_span_id=str(span.parent_span_id) if span.parent_span_id is not None else None,
                operation=str(span.operation),
                status=str(span.status),
                start_time=span.start_time,
                duration_ms=span.duration_ms,
                attributes=dict(span.attributes or {}),
            )
            for span in span_rows
        ],
    )


@router.get("/platform/changes", response_model=list[ChangeRecord])
async def list_platform_changes(
    change_type: str | None = None,
    agent_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
    date_from: str | None = None,
    date_to: str | None = None,
    _admin: dict = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
):
    """Return platform-level audit rows, including Queen events."""
    stmt = select(AgentChange).where(AgentChange.project_id.is_(None))
    if change_type:
        stmt = stmt.where(AgentChange.change_type == change_type)
    if agent_id:
        stmt = stmt.where(AgentChange.agent_id == agent_id)
    if date_from:
        stmt = stmt.where(AgentChange.created_at >= datetime.fromisoformat(date_from))
    if date_to:
        stmt = stmt.where(AgentChange.created_at <= datetime.fromisoformat(date_to))
    stmt = stmt.order_by(AgentChange.created_at.desc()).limit(limit).offset(offset)
    result = await session.execute(stmt)
    return [_serialize_change(change) for change in result.scalars().all()]
