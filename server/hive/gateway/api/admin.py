"""Admin API endpoints for Dashboard.

Platform management endpoints - only accessible to admin users.
"""

from __future__ import annotations

import json
import secrets
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from math import ceil
from pathlib import Path
from typing import TYPE_CHECKING, Literal, Protocol, cast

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
    ArchivedOrphanedProjectResult,
    ArchiveOrphanedProjectsRequest,
    ArchiveOrphanedProjectsResponse,
    AuthorizedUser,
    ChangeRecord,
    ChangeRecordPage,
    CreateInviteCodeRequest,
    FlatMap,
    FlatMapValue,
    InviteCodeInfo,
    JsonMap,
    JsonValue,
    MessageResponse,
    OrphanedProjectInfo,
    PlatformAISettings,
    QueenMonitorStatus,
    ReissueActivationResponse,
    ResetPasswordRequest,
    SkippedOrphanedProjectResult,
    SpanDetail,
    UpdateUserFeishuBindingRequest,
    UpdateUserStatusRequest,
    UpdateUserStatusResponse,
)
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from hive.agent.ai_settings import (
    get_platform_ai_settings,
    platform_ai_settings_from_row,
    upsert_platform_ai_settings,
)
from hive.agent.config import QUEEN_AGENT_ID, QUEEN_PROJECT_ID
from hive.agent.provider_catalog import (
    build_default_provider_catalog,
    get_platform_provider_catalog,
    provider_catalog_to_model_catalog,
    provider_catalog_to_response,
    upsert_platform_provider_catalog,
)
from hive.db import queries
from hive.db.models import (
    AgentChange,
    AgentRun,
    InviteCode,
    LLMProviderCatalog,
    PlatformAuthorizedUser,
    PlatformSkillUserGrant,
    Project,
)
from hive.db.queries import (
    ExternalIdentityConflictError,
    bind_authorized_user_external_identity,
    get_agent_run,
    get_run_spans,
    get_trace_spans,
    list_agent_run_events,
    list_agent_runs,
)
from hive.errors import ConfigError, NotFoundError
from hive.gateway.api.projects import _extract_change_links
from hive.gateway.crypto import encrypt_secret
from hive.gateway.password import hash_password
from hive.gateway.provider_secrets import apply_live_provider_binding_state, provider_requires_secret
from hive.runtime_workspace import default_projects_root, resolve_runtime_path
from hive.skills.registry import SkillRegistry

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = structlog.get_logger("hive.gateway.api.admin")

router = APIRouter(prefix="/api/admin", tags=["admin"], redirect_slashes=False)

type _AuthorizedUserRole = Literal["pm", "admin"]
type _AuthorizedUserStatus = Literal["pending_activation", "active", "disabled"]
type _QueenStatus = Literal["healthy", "running", "delayed", "failed", "never_run"]
type _ProposalRiskLevel = Literal["low", "medium", "high"]
type _InviteCodeStatus = Literal["active", "used", "expired"]
type _TargetAgentRole = Literal["keeper", "scout"]


class PlatformSkillGrantInfo(BaseModel):
    allow_any: bool = False
    allow_override: bool = False
    allowed_skills: list[str] = Field(default_factory=list)


class PlatformSkillCatalogItem(BaseModel):
    skill_name: str
    version: str
    description: str
    source: Literal["builtin", "project-local"] = "builtin"


class PlatformSkillGrantCatalog(BaseModel):
    keeper: list[PlatformSkillCatalogItem] = Field(default_factory=list)
    scout: list[PlatformSkillCatalogItem] = Field(default_factory=list)


class PlatformSkillUserGrantMatrix(BaseModel):
    keeper: PlatformSkillGrantInfo
    scout: PlatformSkillGrantInfo


class PlatformSkillUserPolicyInfo(BaseModel):
    operator_user_id: str
    install_grants: PlatformSkillUserGrantMatrix
    catalog: PlatformSkillGrantCatalog = Field(default_factory=PlatformSkillGrantCatalog)


class PlatformSkillUserPolicyUpdateRequest(BaseModel):
    install_grants: PlatformSkillUserGrantMatrix


class _AuthorizedUserRow(Protocol):
    username: str
    name: str | None
    role: str
    status: str
    activation_token: str | None
    activation_expires_at: datetime | None
    status_changed_at: datetime | None
    status_changed_by: str | None
    feishu_user_id: str | None
    invited_by: str | None
    created_at: datetime
    external_identity_provider: str | None
    external_user_id: str | None
    password_hash: str


class _ProviderCatalogRow(Protocol):
    api_key_secret_enc: str | None
    secret_last_rotated_at: datetime | None
    secret_last_rotated_by: str | None
    secret_binding_mode: str
    secret_binding_status: str
    secret_binding_error: str | None
    secret_last_checked_at: datetime | None
    updated_by: str | None


class _InviteCodeRow(Protocol):
    code: str
    created_by: str
    used_by: str | None
    used_at: datetime | None
    expires_at: datetime


class _AgentRunSummaryRow(Protocol):
    started_at: datetime
    finished_at: datetime | None


class _AgentRunEventRow(Protocol):
    sequence_no: int
    category: str
    event_type: str
    payload: Mapping[str, object] | None
    created_at: datetime


class _ExecutionSpanRow(Protocol):
    run_id: str | None
    span_id: str
    parent_span_id: str | None
    operation: str
    status: str
    start_time: datetime
    duration_ms: int
    attributes: Mapping[str, object] | None


class _ProjectMaintenanceRow(Protocol):
    id: str
    name: str
    status: str
    pm_user_id: str | None
    config_path: str
    created_at: datetime


def _as_authorized_user_row(row: PlatformAuthorizedUser) -> _AuthorizedUserRow:
    return cast(_AuthorizedUserRow, row)


def _as_provider_catalog_row(row: LLMProviderCatalog) -> _ProviderCatalogRow:
    return cast(_ProviderCatalogRow, row)


def _as_invite_code_row(row: InviteCode) -> _InviteCodeRow:
    return cast(_InviteCodeRow, row)


def _as_agent_run_summary_row(row: AgentRun) -> _AgentRunSummaryRow:
    return cast(_AgentRunSummaryRow, row)


def _as_agent_run_event_row(row: object) -> _AgentRunEventRow:
    return cast(_AgentRunEventRow, row)


def _as_execution_span_row(row: object) -> _ExecutionSpanRow:
    return cast(_ExecutionSpanRow, row)


def _as_project_maintenance_row(row: object) -> _ProjectMaintenanceRow:
    return cast(_ProjectMaintenanceRow, row)


def _json_value(value: object) -> JsonValue:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, list):
        return [_json_value(item) for item in value]
    if isinstance(value, Mapping):
        return {str(key): _json_value(item) for key, item in value.items()}
    raise TypeError(f"Unsupported JSON value {value!r}.")


def _json_map(value: Mapping[str, object] | None) -> JsonMap:
    if value is None:
        return {}
    return {str(key): _json_value(item) for key, item in value.items()}


def _flat_map_value(value: object) -> FlatMapValue:
    if value is None or isinstance(value, (str, bool)):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return value
    if isinstance(value, list):
        if not value:
            return cast(list[str], [])
        if all(isinstance(item, str) for item in value):
            return list(value)
        if all(isinstance(item, bool) for item in value):
            return list(value)
        if all(isinstance(item, int) and not isinstance(item, bool) for item in value):
            return [int(item) for item in value]
        if all(isinstance(item, float) and not isinstance(item, bool) for item in value):
            return [float(item) for item in value]
    raise TypeError(f"Unsupported flat value {value!r}.")


def _flat_map(value: Mapping[str, object] | None) -> FlatMap:
    if value is None:
        return {}
    return {str(key): _flat_map_value(item) for key, item in value.items()}


def _serialize_user_role(value: object) -> _AuthorizedUserRole:
    if value in {"pm", "admin"}:
        return cast(_AuthorizedUserRole, value)
    raise ValueError(f"Unsupported user role: {value!r}")


def _serialize_user_status(value: object) -> _AuthorizedUserStatus:
    if value in {"pending_activation", "active", "disabled"}:
        return cast(_AuthorizedUserStatus, value)
    raise ValueError(f"Unsupported user status: {value!r}")


def _serialize_invite_status(*, used_by: str | None, expires_at: datetime, now: datetime) -> _InviteCodeStatus:
    if used_by:
        return "used"
    if expires_at < now:
        return "expired"
    return "active"


def _serialize_authorized_user(user: PlatformAuthorizedUser) -> AuthorizedUser:
    user_row = _as_authorized_user_row(user)
    return AuthorizedUser(
        username=user_row.username,
        name=user_row.name,
        role=_serialize_user_role(user_row.role),
        status=_serialize_user_status(user_row.status),
        activation_expires_at=user_row.activation_expires_at,
        status_changed_at=user_row.status_changed_at,
        status_changed_by=user_row.status_changed_by,
        feishu_user_id=user_row.feishu_user_id,
        invited_by=user_row.invited_by,
        created_at=user_row.created_at,
    )


def _normalize_allowed_skill_names(names: list[str]) -> list[str]:
    normalized: list[str] = []
    seen: set[str] = set()
    for name in names:
        item = name.strip()
        if not item or item in seen:
            continue
        seen.add(item)
        normalized.append(item)
    return normalized


def _skill_grant_from_row(row: PlatformSkillUserGrant | None) -> PlatformSkillGrantInfo:
    if row is None:
        return PlatformSkillGrantInfo()
    allowed_skills = row.allowed_skills if isinstance(row.allowed_skills, list) else []
    return PlatformSkillGrantInfo(
        allow_any=bool(row.allow_any),
        allow_override=bool(row.allow_override),
        allowed_skills=_normalize_allowed_skill_names([item for item in allowed_skills if isinstance(item, str)]),
    )


def _normalize_skill_user_grant_matrix(matrix: PlatformSkillUserGrantMatrix) -> PlatformSkillUserGrantMatrix:
    return PlatformSkillUserGrantMatrix(
        keeper=PlatformSkillGrantInfo(
            allow_any=matrix.keeper.allow_any,
            allow_override=matrix.keeper.allow_override,
            allowed_skills=_normalize_allowed_skill_names(matrix.keeper.allowed_skills),
        ),
        scout=PlatformSkillGrantInfo(
            allow_any=matrix.scout.allow_any,
            allow_override=matrix.scout.allow_override,
            allowed_skills=_normalize_allowed_skill_names(matrix.scout.allowed_skills),
        ),
    )


def _build_platform_skill_catalog() -> PlatformSkillGrantCatalog:
    registry = SkillRegistry()
    names = registry.list_names()
    catalog: dict[_TargetAgentRole, list[PlatformSkillCatalogItem]] = {"keeper": [], "scout": []}
    for target_role in ("keeper", "scout"):
        for skill_name in names:
            try:
                meta = registry.get_for_agent_role(skill_name, agent_role=target_role)
            except NotFoundError:
                continue
            catalog[target_role].append(
                PlatformSkillCatalogItem(
                    skill_name=meta.name,
                    version=meta.version,
                    description=meta.description,
                    source=cast(Literal["builtin", "project-local"], meta.provenance),
                )
            )
        catalog[target_role].sort(key=lambda item: item.skill_name)
    return PlatformSkillGrantCatalog(keeper=catalog["keeper"], scout=catalog["scout"])


async def _get_pm_skill_grant_user(session: AsyncSession, *, username: str) -> PlatformAuthorizedUser:
    result = await session.execute(select(PlatformAuthorizedUser).where(PlatformAuthorizedUser.username == username))
    user = result.scalars().first()
    if user is None:
        raise HTTPException(status_code=404, detail=f"PM user not found: {username}")
    if user.role != "pm":
        raise HTTPException(status_code=400, detail="Skill governance grants can only target PM users")
    return user


def _serialize_skill_user_policy_diff(
    policy: PlatformSkillUserPolicyInfo,
    *,
    updated_by: str,
) -> str:
    payload = {
        "scope": "platform_skill_user_grants",
        "operator_user_id": policy.operator_user_id,
        "install_grants": policy.install_grants.model_dump(mode="json"),
        "updated_by": updated_by,
    }
    return json.dumps(payload, sort_keys=True)


async def _get_skill_user_grant(
    session: AsyncSession,
    *,
    operator_user_id: str,
    target_agent_role: _TargetAgentRole,
) -> PlatformSkillUserGrant | None:
    result = await session.execute(
        select(PlatformSkillUserGrant).where(
            PlatformSkillUserGrant.operator_user_id == operator_user_id,
            PlatformSkillUserGrant.target_agent_role == target_agent_role,
        )
    )
    return result.scalars().first()


async def _build_skill_user_policy(
    session: AsyncSession,
    *,
    operator_user_id: str,
) -> PlatformSkillUserPolicyInfo:
    keeper = await _get_skill_user_grant(session, operator_user_id=operator_user_id, target_agent_role="keeper")
    scout = await _get_skill_user_grant(session, operator_user_id=operator_user_id, target_agent_role="scout")
    return PlatformSkillUserPolicyInfo(
        operator_user_id=operator_user_id,
        install_grants=PlatformSkillUserGrantMatrix(
            keeper=_skill_grant_from_row(keeper),
            scout=_skill_grant_from_row(scout),
        ),
        catalog=_build_platform_skill_catalog(),
    )


async def _upsert_skill_user_grant(
    session: AsyncSession,
    *,
    operator_user_id: str,
    target_agent_role: _TargetAgentRole,
    grant: PlatformSkillGrantInfo,
    updated_by: str,
) -> None:
    row = await _get_skill_user_grant(
        session,
        operator_user_id=operator_user_id,
        target_agent_role=target_agent_role,
    )
    if row is None:
        session.add(
            PlatformSkillUserGrant(
                operator_user_id=operator_user_id,
                target_agent_role=target_agent_role,
                allow_any=grant.allow_any,
                allow_override=grant.allow_override,
                allowed_skills=_normalize_allowed_skill_names(grant.allowed_skills),
                updated_by=updated_by,
            )
        )
        return
    row.allow_any = grant.allow_any
    row.allow_override = grant.allow_override
    row.allowed_skills = _normalize_allowed_skill_names(grant.allowed_skills)
    row.updated_at = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
    row.updated_by = updated_by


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


def get_projects_root() -> Path:
    """Get the runtime projects root used for config-path maintenance checks."""
    return default_projects_root()


def _next_activation_expiry() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None, microsecond=0) + timedelta(hours=24)


def _build_activation_url(*, dashboard_base_url: str, activation_token: str) -> str:
    return f"{dashboard_base_url.rstrip('/')}/activate?token={activation_token}"


def require_admin(current_user: dict = Depends(get_current_user)):
    """Require admin role."""
    if current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return current_user


async def _active_owned_project_ids(session: AsyncSession, *, username: str) -> list[str]:
    result = await session.execute(
        select(Project.id).where(
            Project.pm_user_id == username,
            Project.status == "active",
        )
    )
    return [row[0] for row in result.all()]


async def _active_admin_count(session: AsyncSession) -> int:
    result = await session.execute(
        select(PlatformAuthorizedUser).where(
            PlatformAuthorizedUser.role == "admin",
            PlatformAuthorizedUser.status == "active",
        )
    )
    return len(result.scalars().all())


def _serialize_orphaned_project(project: object) -> OrphanedProjectInfo:
    project_row = _as_project_maintenance_row(project)
    return OrphanedProjectInfo(
        project_id=project_row.id,
        project_name=project_row.name,
        pm_user_id=project_row.pm_user_id,
        config_path=project_row.config_path,
        created_at=project_row.created_at,
    )


async def _list_orphaned_projects(session: AsyncSession, *, projects_root: Path) -> list[object]:
    projects = await queries.list_active_projects(session)
    orphaned_projects: list[object] = []
    for project in projects:
        project_row = _as_project_maintenance_row(project)
        config_path = resolve_runtime_path(project_row.config_path, projects_root=projects_root)
        if not config_path.exists():
            orphaned_projects.append(project)

    orphaned_projects.sort(key=lambda project: _as_project_maintenance_row(project).created_at)
    return orphaned_projects


def _project_runtime_config_exists(project: object, *, projects_root: Path) -> bool:
    project_row = _as_project_maintenance_row(project)
    config_path = resolve_runtime_path(project_row.config_path, projects_root=projects_root)
    return config_path.exists()


def _serialize_archived_orphaned_project_result(project: object) -> ArchivedOrphanedProjectResult:
    project_row = _as_project_maintenance_row(project)
    return ArchivedOrphanedProjectResult(
        project_id=project_row.id,
        project_name=project_row.name,
    )


def _build_skipped_orphaned_project_result(
    *,
    project_id: str,
    project: object | None,
    projects_root: Path,
) -> SkippedOrphanedProjectResult:
    if project is None:
        return SkippedOrphanedProjectResult(
            project_id=project_id,
            reason="project_not_found",
            message="Project row no longer exists.",
        )

    project_row = _as_project_maintenance_row(project)
    if project_row.status == "archived":
        return SkippedOrphanedProjectResult(
            project_id=project_row.id,
            project_name=project_row.name,
            reason="already_archived",
            message="Project is already archived.",
        )
    if project_row.status != "active":
        return SkippedOrphanedProjectResult(
            project_id=project_row.id,
            project_name=project_row.name,
            reason="not_active",
            message=(
                f"Project status is '{project_row.status}', so it is no longer an active orphaned runtime project."
            ),
        )
    if _project_runtime_config_exists(project, projects_root=projects_root):
        return SkippedOrphanedProjectResult(
            project_id=project_row.id,
            project_name=project_row.name,
            reason="runtime_config_present",
            message="Runtime config is present again, so archival is no longer required.",
        )
    return SkippedOrphanedProjectResult(
        project_id=project_row.id,
        project_name=project_row.name,
        reason="not_currently_orphaned",
        message="Project is no longer classified as an orphaned runtime project.",
    )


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
    provider_row = _as_provider_catalog_row(await _get_or_create_provider_row(session, provider_id))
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
    provider_row = _as_provider_catalog_row(await _get_or_create_provider_row(session, provider_id))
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
    catalog = await get_platform_provider_catalog(session)
    return platform_ai_settings_from_row(row, catalog=catalog)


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
        created_at=_as_utc_datetime(change.created_at),
        applied_at=_serialize_applied_at(proposal_metadata),
    )


def _serialize_proposal_risk_level(value: object) -> _ProposalRiskLevel | None:
    if value in {"low", "medium", "high"}:
        return cast(_ProposalRiskLevel, value)
    return None


def _serialize_optional_bool(value: object) -> bool | None:
    return value if isinstance(value, bool) else None


def _serialize_optional_json_map(value: object) -> JsonMap | None:
    return _json_map(value) if isinstance(value, Mapping) else None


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
        return _as_utc_datetime(datetime.fromisoformat(applied_at))
    except ValueError:
        return None


def _as_utc_datetime(value: datetime) -> datetime:
    """Serialize DB-naive UTC timestamps as explicit UTC at API boundaries."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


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
) -> _QueenStatus:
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


@router.get("/skill-governance/users/{username}", response_model=PlatformSkillUserPolicyInfo)
async def get_skill_user_policy(
    username: str,
    _admin: dict = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
):
    """Return platform skill grants for one PM user account."""
    normalized_username = username.strip()
    await _get_pm_skill_grant_user(session, username=normalized_username)
    return await _build_skill_user_policy(session, operator_user_id=normalized_username)


@router.put("/skill-governance/users/{username}", response_model=PlatformSkillUserPolicyInfo)
async def update_skill_user_policy(
    username: str,
    request: PlatformSkillUserPolicyUpdateRequest,
    admin: dict = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
):
    """Replace platform skill grants for one PM user account."""
    normalized_username = username.strip()
    await _get_pm_skill_grant_user(session, username=normalized_username)
    normalized_grants = _normalize_skill_user_grant_matrix(request.install_grants)
    for target_role in ("keeper", "scout"):
        await _upsert_skill_user_grant(
            session,
            operator_user_id=normalized_username,
            target_agent_role=target_role,
            grant=getattr(normalized_grants, target_role),
            updated_by=admin["user_id"],
        )

    policy = PlatformSkillUserPolicyInfo(
        operator_user_id=normalized_username,
        install_grants=normalized_grants,
        catalog=_build_platform_skill_catalog(),
    )
    session.add(
        AgentChange(
            project_id=None,
            agent_id="gateway:admin-skill-governance",
            change_type="config_update",
            description=f"Updated skill governance grants for PM user {normalized_username}",
            diff_content=_serialize_skill_user_policy_diff(policy, updated_by=admin["user_id"]),
            triggered_by="system",
            approved_by=admin["user_id"],
            status="applied",
        )
    )
    await session.commit()
    return policy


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
            status_changed_at=datetime.now(UTC).replace(tzinfo=None, microsecond=0),
            status_changed_by=admin["user_id"],
            invited_by=admin["user_id"],
        )
    else:
        activation_token = secrets.token_urlsafe(24)
        activation_expires_at = _next_activation_expiry()
        user = PlatformAuthorizedUser(
            username=normalized_username,
            password_hash=hash_password(secrets.token_urlsafe(24)),
            role=request.role,
            status="pending_activation",
            activation_token=activation_token,
            activation_expires_at=activation_expires_at,
            status_changed_at=datetime.now(UTC).replace(tzinfo=None, microsecond=0),
            status_changed_by=admin["user_id"],
            invited_by=admin["user_id"],
        )
        activation_url = _build_activation_url(
            dashboard_base_url=dashboard_base_url,
            activation_token=activation_token,
        )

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
    user_row = _as_authorized_user_row(db_user)
    if user_row.status != "pending_activation":
        raise HTTPException(
            status_code=409,
            detail="Only pending-activation users can receive a new activation link",
        )

    user_row.activation_token = secrets.token_urlsafe(24)
    user_row.activation_expires_at = _next_activation_expiry()
    await session.commit()
    await session.refresh(db_user)

    activation_url = _build_activation_url(
        dashboard_base_url=dashboard_base_url,
        activation_token=user_row.activation_token,
    )
    logger.info(
        "admin.user_activation_reissued",
        username=username,
        by=admin["user_id"],
        expires_at=user_row.activation_expires_at,
    )

    return ReissueActivationResponse(
        user=_serialize_authorized_user(db_user),
        activation_url=activation_url,
    )


@router.patch("/users/{username}/status", response_model=UpdateUserStatusResponse)
async def update_user_status(
    username: str,
    request: UpdateUserStatusRequest,
    admin: dict = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
    dashboard_base_url: str = Depends(get_dashboard_base_url),
):
    """Disable or re-enable one platform user without deleting audit history."""
    result = await session.execute(select(PlatformAuthorizedUser).where(PlatformAuthorizedUser.username == username))
    db_user = result.scalars().first()
    if db_user is None:
        raise HTTPException(status_code=404, detail="User not found")
    user_row = _as_authorized_user_row(db_user)

    requested_status = request.status
    activation_url: str | None = None

    if requested_status == "disabled":
        if username == admin["user_id"]:
            raise HTTPException(status_code=409, detail="Admins cannot disable their own account")
        if user_row.status == "disabled":
            raise HTTPException(status_code=409, detail="User is already disabled")

        owned_project_ids = await _active_owned_project_ids(session, username=username)
        if owned_project_ids:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Disable blocked because this user still owns active projects: "
                    + ", ".join(owned_project_ids)
                ),
            )

        if user_row.role == "admin" and user_row.status == "active":
            if await _active_admin_count(session) <= 1:
                raise HTTPException(status_code=409, detail="Cannot disable the last active admin")

        user_row.status = "disabled"
        user_row.activation_token = None
        user_row.activation_expires_at = None
    else:
        if user_row.status != "disabled":
            raise HTTPException(status_code=409, detail="Only disabled users can be re-enabled")

        user_row.status = requested_status
        if requested_status == "pending_activation":
            user_row.activation_token = secrets.token_urlsafe(24)
            user_row.activation_expires_at = _next_activation_expiry()
            activation_url = _build_activation_url(
                dashboard_base_url=dashboard_base_url,
                activation_token=user_row.activation_token,
            )
        else:
            user_row.activation_token = None
            user_row.activation_expires_at = None

    user_row.status_changed_at = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
    user_row.status_changed_by = admin["user_id"]

    session.add(
        AgentChange(
            project_id=None,
            agent_id=f"gateway:admin-user:{username}",
            change_type="config_update",
            description=f"Updated platform user status for {username} to {requested_status}",
            diff_content=(
                f"scope=platform_authorized_user\nusername={username}\n"
                f"status={requested_status}\nupdated_by={admin['user_id']}"
            ),
            triggered_by="system",
            approved_by=admin["user_id"],
            status="applied",
        )
    )
    await session.commit()
    await session.refresh(db_user)

    logger.info(
        "admin.user_status_updated",
        username=username,
        status=requested_status,
        by=admin["user_id"],
    )

    return UpdateUserStatusResponse(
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
    user_row = _as_authorized_user_row(db_user)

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
        user_row.feishu_user_id = normalized_feishu_user_id
    else:
        user_row.feishu_user_id = None
        user_row.external_identity_provider = None
        user_row.external_user_id = None
    await session.commit()
    await session.refresh(db_user)

    logger.info(
        "admin.user_feishu_binding_updated",
        username=username,
        feishu_user_id=normalized_feishu_user_id,
        by=admin["user_id"],
    )

    return _serialize_authorized_user(db_user)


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
    user_row = _as_authorized_user_row(db_user)
    if user_row.status == "disabled":
        raise HTTPException(status_code=409, detail="Re-enable the user before resetting the password")

    user_row.password_hash = hash_password(request.new_password)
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
            code=invite_row.code,
            created_by=invite_row.created_by,
            used_by=invite_row.used_by,
            used_at=invite_row.used_at,
            expires_at=invite_row.expires_at,
            status=_serialize_invite_status(
                used_by=invite_row.used_by,
                expires_at=invite_row.expires_at,
                now=now,
            ),
        )
        for invite_row in (_as_invite_code_row(code) for code in codes)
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

    invite_row = _as_invite_code_row(invite)
    return InviteCodeInfo(
        code=invite_row.code,
        created_by=invite_row.created_by,
        used_by=None,
        used_at=None,
        expires_at=invite_row.expires_at,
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
    last_success_row = _as_agent_run_summary_row(last_success) if last_success is not None else None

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
        last_success_at=last_success_row.started_at if last_success_row is not None else None,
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
                sequence_no=event_row.sequence_no,
                category=event_row.category,
                event_type=event_row.event_type,
                payload=_json_map(event_row.payload),
                created_at=event_row.created_at,
            )
            for event_row in (_as_agent_run_event_row(event) for event in events)
        ],
        spans=[
            SpanDetail(
                span_id=span_row.span_id,
                parent_span_id=span_row.parent_span_id,
                operation=span_row.operation,
                status=span_row.status,
                start_time=span_row.start_time,
                duration_ms=span_row.duration_ms,
                attributes=_flat_map(span_row.attributes),
            )
            for span_row in (_as_execution_span_row(span) for span in span_rows)
        ],
    )


@router.get("/platform/orphaned-projects", response_model=list[OrphanedProjectInfo])
async def list_orphaned_projects(
    _admin: dict = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
    projects_root: Path = Depends(get_projects_root),
):
    """Return active DB projects whose runtime config is missing on disk."""
    orphaned_projects = await _list_orphaned_projects(session, projects_root=projects_root)
    return [_serialize_orphaned_project(project) for project in orphaned_projects]


@router.post("/platform/orphaned-projects/archive", response_model=ArchiveOrphanedProjectsResponse)
async def archive_orphaned_projects(
    request: ArchiveOrphanedProjectsRequest,
    admin: dict = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
    projects_root: Path = Depends(get_projects_root),
):
    """Archive the requested stale projects if their runtime config is still missing."""
    orphaned_projects = await _list_orphaned_projects(session, projects_root=projects_root)
    orphaned_by_id = {
        _as_project_maintenance_row(project).id: project for project in orphaned_projects
    }
    requested_rows_result = await session.execute(
        select(Project).where(Project.id.in_(request.project_ids))
    )
    requested_projects = {
        _as_project_maintenance_row(project).id: project
        for project in requested_rows_result.scalars().all()
    }

    archived_project_ids: list[str] = []
    skipped_project_ids: list[str] = []
    archived_projects: list[ArchivedOrphanedProjectResult] = []
    skipped_projects: list[SkippedOrphanedProjectResult] = []
    for project_id in request.project_ids:
        project = orphaned_by_id.get(project_id)
        if project is None:
            skipped_project_ids.append(project_id)
            skipped_projects.append(
                _build_skipped_orphaned_project_result(
                    project_id=project_id,
                    project=requested_projects.get(project_id),
                    projects_root=projects_root,
                )
            )
            continue
        _as_project_maintenance_row(project).status = "archived"
        archived_project_ids.append(project_id)
        archived_projects.append(_serialize_archived_orphaned_project_result(project))

    audit_change_id: str | None = None
    audit_agent_id: str | None = None
    if archived_project_ids:
        audit_change = AgentChange(
            project_id=None,
            agent_id="gateway:admin-orphaned-projects",
            change_type="manual",
            description="Archived stale projects with missing runtime configs.",
            diff_content=(
                "scope=platform_orphaned_projects\n"
                f"archived_project_ids={','.join(archived_project_ids)}\n"
                f"skipped_project_ids={','.join(skipped_project_ids)}\n"
                f"approved_by={admin['user_id']}"
            ),
            triggered_by="system",
            approved_by=admin["user_id"],
            status="applied",
        )
        session.add(audit_change)
        await session.flush()
        await session.commit()
        audit_change_id = str(audit_change.id) if getattr(audit_change, "id", None) is not None else None
        audit_agent_id = cast(str, audit_change.agent_id)
        logger.info(
            "admin.orphaned_projects_archived",
            approved_by=admin["user_id"],
            archived_project_ids=archived_project_ids,
            skipped_project_ids=skipped_project_ids,
            audit_change_id=audit_change_id,
        )

    return ArchiveOrphanedProjectsResponse(
        archived_projects=archived_projects,
        skipped_projects=skipped_projects,
        archived_project_ids=archived_project_ids,
        skipped_project_ids=skipped_project_ids,
        audit_change_id=audit_change_id,
        audit_agent_id=audit_agent_id,
    )


@router.get("/platform/changes", response_model=ChangeRecordPage)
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
    filters = [AgentChange.project_id.is_(None)]
    if change_type:
        filters.append(AgentChange.change_type == change_type)
    if agent_id:
        filters.append(AgentChange.agent_id == agent_id)
    if date_from:
        filters.append(AgentChange.created_at >= datetime.fromisoformat(date_from))
    if date_to:
        filters.append(AgentChange.created_at <= datetime.fromisoformat(date_to))
    total_result = await session.execute(select(func.count()).select_from(AgentChange).where(*filters))
    total_count = int(total_result.scalar() or 0)
    stmt = select(AgentChange).where(*filters)
    stmt = stmt.order_by(AgentChange.created_at.desc()).limit(limit).offset(offset)
    result = await session.execute(stmt)
    return ChangeRecordPage(
        items=[_serialize_change(change) for change in result.scalars().all()],
        total_count=total_count,
    )
