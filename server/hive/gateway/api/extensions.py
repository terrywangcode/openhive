"""Local marketplace API endpoints for the Extension Hub."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Literal, Protocol, cast

from fastapi import APIRouter, Depends, HTTPException, Query
from packages.shared.api_types import (
    AssignExtensionRequest,
    AuthorizedProjectExtensionItem,
    ExtensionCatalogRecord,
    InstalledExtensionRecord,
    InstalledSkillAssignmentInfo,
    InstallExtensionRequest,
    InstallExtensionResponse,
    ListAuthorizedProjectExtensionsResponse,
    ListExtensionCatalogResponse,
    ListInstalledExtensionsResponse,
    ListMarketplaceSourcesResponse,
    ListPlatformExtensionEntitlementsResponse,
    ListPlatformExtensionGovernanceResponse,
    ListProjectExtensionAuthorizationsResponse,
    ListVisibleExtensionCatalogResponse,
    MarketplaceSourceRecord,
    PlatformExtensionEntitlementRecord,
    PlatformExtensionEntitlementRights,
    PlatformExtensionGovernanceRecord,
    PlatformExtensionVisibility,
    ProjectExtensionAssignment,
    ProjectExtensionAuthorizationRecord,
    ProjectExtensionAuthorizationUpdateRequest,
    SetExtensionEnabledRequest,
    SetExtensionEnabledResponse,
    SyncMarketplaceSourceResponse,
    UnassignExtensionRequest,
    UpdateExtensionAssignmentVersionRequest,
    UpdateExtensionAssignmentVersionResponse,
    UpdatePlatformExtensionEntitlementRequest,
    UpdatePlatformExtensionGovernanceRequest,
    VisibleExtensionCatalogItem,
)
from sqlalchemy import select

from hive.config import load_group_config, load_project_config
from hive.db.models import (
    Agent,
    AgentChange,
    ExtensionAssignment,
    PlatformExtensionEntitlement,
    PlatformExtensionGovernance,
    Project,
)
from hive.extensions.activation import sync_extension_managed_skills_for_project
from hive.extensions.catalog import MarketplaceSourceType as CatalogMarketplaceSourceType
from hive.extensions.hub import (
    CatalogEntryNotFoundError,
    ExtensionCatalogQuery,
    ExtensionEnablementNotAllowedError,
    ExtensionInstallationNotAllowedError,
    InstalledExtensionNotFoundError,
    LocalExtensionMarketplaceService,
    MarketplaceSourceNotFoundError,
    MarketplaceSourceSyncError,
)
from hive.extensions.models import TrustTier
from hive.extensions.policy import PlatformExtensionEntitlementRights as PolicyPlatformExtensionEntitlementRights
from hive.extensions.policy import (
    extension_assignment_decision,
    normalize_platform_extension_entitlement_rights,
    platform_extension_entitlement_is_usable,
)
from hive.gateway.api.projects import (
    _raise_archived_project_read_only,
    _serialize_installed_skill_assignments,
)
from hive.policy import PolicyDecision, PolicyEffect
from hive.skills.backfill import InstalledSkillBackfillService

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/api/extensions", tags=["extensions"], redirect_slashes=False)
_EXTENSIONS_AUDIT_AGENT_ID = "gateway:extensions"

type _MarketplaceSourceType = Literal[
    "built_in",
    "community_registry",
    "private_registry",
    "local_upload",
]
type _ExtensionInstallState = Literal["installed", "failed", "pending", "removed"]
type _ExtensionAssignmentType = Literal["project", "agent", "blueprint_default"]


class _ExtensionAssignmentRow(Protocol):
    project_id: str
    extension_id: str
    version: str
    assignment_type: str
    agent_id: str | None
    enabled: bool
    assigned_at: datetime
    assigned_by: str


class _PlatformExtensionGovernanceRow(Protocol):
    extension_id: str
    visibility: str
    created_at: datetime
    updated_at: datetime
    updated_by: str


class _PlatformExtensionEntitlementRow(Protocol):
    extension_id: str
    operator_user_id: str
    can_assign: bool
    can_edit_local_copy: bool
    can_pin_version: bool
    can_upgrade_version: bool
    can_override_source: bool
    can_promote_shared: bool
    created_at: datetime
    updated_at: datetime
    updated_by: str


class _AgentRow(Protocol):
    project_id: str


class _AgentTargetRow(Protocol):
    id: str
    project_id: str
    role: str
    group_id: str | None


@dataclass(frozen=True)
class _ExtensionTargetContext:
    target_agent_id: str
    target_agent_role: Literal["keeper", "scout"]
    group_id: str | None = None


def _as_extension_assignment_row(row: ExtensionAssignment) -> _ExtensionAssignmentRow:
    return cast(_ExtensionAssignmentRow, row)


def _as_platform_extension_governance_row(row: PlatformExtensionGovernance) -> _PlatformExtensionGovernanceRow:
    return cast(_PlatformExtensionGovernanceRow, row)


def _as_platform_extension_entitlement_row(row: PlatformExtensionEntitlement) -> _PlatformExtensionEntitlementRow:
    return cast(_PlatformExtensionEntitlementRow, row)


def _as_agent_target_row(row: Agent) -> _AgentTargetRow:
    return cast(_AgentTargetRow, row)


def _serialize_marketplace_source_type(value: object) -> _MarketplaceSourceType:
    if value in {"built_in", "community_registry", "private_registry", "local_upload"}:
        return cast(_MarketplaceSourceType, value)
    raise ValueError(f"Unsupported marketplace source type: {value!r}")


def _serialize_install_state(value: object) -> _ExtensionInstallState:
    if value in {"installed", "failed", "pending", "removed"}:
        return cast(_ExtensionInstallState, value)
    raise ValueError(f"Unsupported extension install state: {value!r}")


def _serialize_assignment_type(value: object) -> _ExtensionAssignmentType:
    if value in {"project", "agent", "blueprint_default"}:
        return cast(_ExtensionAssignmentType, value)
    raise ValueError(f"Unsupported extension assignment type: {value!r}")


async def get_current_user() -> dict:
    """Get current authenticated user from session."""
    raise NotImplementedError("Must be overridden by main.py")


def get_extension_marketplace_service() -> LocalExtensionMarketplaceService:
    """Get the local extension marketplace service."""
    raise NotImplementedError("Must be overridden by main.py")


async def get_db_session() -> AsyncSession:
    """Get database session."""
    raise NotImplementedError("Must be overridden by main.py")


def get_workspace() -> Path:
    """Get the runtime workspace root."""
    raise NotImplementedError("Must be overridden by main.py")


@router.get(
    "/projects/{project_id}/authorizations",
    response_model=ListProjectExtensionAuthorizationsResponse,
)
async def list_project_extension_authorizations(
    project_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ListProjectExtensionAuthorizationsResponse:
    del project_id, current_user, session
    raise HTTPException(
        status_code=410,
        detail="Project extension authorizations are retired. Grant extension permissions to PM users instead.",
    )


@router.put(
    "/projects/{project_id}/authorizations/{extension_id}",
    response_model=ProjectExtensionAuthorizationRecord,
)
async def update_project_extension_authorization(
    project_id: str,
    extension_id: str,
    request: ProjectExtensionAuthorizationUpdateRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    service: LocalExtensionMarketplaceService = Depends(get_extension_marketplace_service),
) -> ProjectExtensionAuthorizationRecord:
    del project_id, extension_id, request, current_user, session, service
    raise HTTPException(
        status_code=410,
        detail="Project extension authorizations are retired. Grant extension permissions to PM users instead.",
    )


@router.delete(
    "/projects/{project_id}/authorizations/{extension_id}",
    response_model=ProjectExtensionAuthorizationRecord,
)
async def delete_project_extension_authorization(
    project_id: str,
    extension_id: str,
    operator_user_id: str | None = Query(default=None),
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ProjectExtensionAuthorizationRecord:
    del project_id, extension_id, operator_user_id, current_user, session
    raise HTTPException(
        status_code=410,
        detail="Project extension authorizations are retired. Revoke PM extension permissions instead.",
    )


@router.get(
    "/projects/{project_id}/authorized",
    response_model=ListAuthorizedProjectExtensionsResponse,
)
async def list_project_authorized_extensions(
    project_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    service: LocalExtensionMarketplaceService = Depends(get_extension_marketplace_service),
) -> ListAuthorizedProjectExtensionsResponse:
    await _get_project_for_user(project_id, current_user, session)
    governance_by_extension, entitlements_by_extension = await _load_platform_extension_visibility(
        session=session,
    )
    assignments = await _list_project_extension_assignments(
        session=session,
        project_id=project_id,
    )
    assignments_by_extension: dict[str, list[ProjectExtensionAssignment]] = {}
    for assignment in assignments:
        assignments_by_extension.setdefault(assignment.extension_id, []).append(_serialize_assignment(assignment))

    catalog_lookup = {item.extension_id: item for item in service.list_catalog_entries()}
    installed_lookup = {item.extension_id: item for item in service.list_installed_extensions()}
    items: list[AuthorizedProjectExtensionItem] = []
    current_operator_id = str(current_user.get("user_id") or "")
    for extension_id, catalog in catalog_lookup.items():
        if catalog is None:
            continue
        governance = _serialize_platform_extension_governance_for_catalog(
            extension_id=extension_id,
            governance_by_extension=governance_by_extension,
            entitlements_by_extension=entitlements_by_extension,
        )
        if not _platform_extension_is_visible_to_user(governance=governance, current_user=current_user):
            continue
        entitlement = _find_platform_extension_entitlement_for_operator(
            entitlements=entitlements_by_extension.get(extension_id, []),
            operator_user_id=current_operator_id,
        )
        if current_user.get("role") != "admin" and entitlement is None:
            continue
        if entitlement is None:
            entitlement = _admin_implicit_platform_extension_entitlement(
                extension_id=extension_id,
                operator_user_id=current_operator_id or str(current_user.get("role") or "admin"),
            )
        rights = _entitlement_rights_from_row(entitlement)
        if current_user.get("role") != "admin" and not platform_extension_entitlement_is_usable(rights):
            continue
        items.append(
            AuthorizedProjectExtensionItem(
                catalog=ExtensionCatalogRecord.model_validate(catalog.model_dump(mode="json")),
                installed=(
                    InstalledExtensionRecord.model_validate(installed_lookup[extension_id].model_dump(mode="json"))
                    if extension_id in installed_lookup
                    else None
                ),
                entitlement=_serialize_platform_extension_entitlement(entitlement),
                assignments=assignments_by_extension.get(extension_id, []),
            )
        )

    return ListAuthorizedProjectExtensionsResponse(
        project_id=project_id,
        items=items,
        total=len(items),
    )


@router.get("/governance", response_model=ListPlatformExtensionGovernanceResponse)
async def list_platform_extension_governance(
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    service: LocalExtensionMarketplaceService = Depends(get_extension_marketplace_service),
) -> ListPlatformExtensionGovernanceResponse:
    _require_admin_user(current_user)
    governance_by_extension, entitlements_by_extension = await _load_platform_extension_visibility(
        session=session,
    )
    items = [
        _serialize_platform_extension_governance_for_catalog(
            extension_id=catalog_item.extension_id,
            governance_by_extension=governance_by_extension,
            entitlements_by_extension=entitlements_by_extension,
        )
        for catalog_item in service.list_catalog_entries()
    ]
    return ListPlatformExtensionGovernanceResponse(items=items, total=len(items))


@router.put("/governance/{extension_id}", response_model=PlatformExtensionGovernanceRecord)
async def update_platform_extension_governance(
    extension_id: str,
    request: UpdatePlatformExtensionGovernanceRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    service: LocalExtensionMarketplaceService = Depends(get_extension_marketplace_service),
) -> PlatformExtensionGovernanceRecord:
    _require_admin_user(current_user)
    catalog_entry = _find_catalog_extension_entry(service=service, extension_id=extension_id)
    if catalog_entry is None:
        raise HTTPException(status_code=404, detail=f"Extension {extension_id!r} was not found in the local catalog.")

    record = await _upsert_platform_extension_governance(
        session=session,
        extension_id=extension_id,
        visibility=request.visibility,
        entitled_operator_user_ids=request.entitled_operator_user_ids,
        updated_by=current_user["user_id"],
    )
    await _write_extension_audit_event(
        session=session,
        current_user=current_user,
        change_type="extension_platform_governance_update",
        description=(f"Updated platform extension governance for {extension_id!r}."),
        payload={
            "event_type": "extension_platform_governance_update",
            "extension_id": extension_id,
            "visibility": record.visibility,
            "entitled_operator_user_ids": sorted(request.entitled_operator_user_ids),
            "catalog_version": catalog_entry.version,
        },
    )
    return record


@router.get("/entitlements", response_model=ListPlatformExtensionEntitlementsResponse)
async def list_platform_extension_entitlements(
    extension_id: str | None = Query(default=None),
    operator_user_id: str | None = Query(default=None),
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ListPlatformExtensionEntitlementsResponse:
    _require_admin_user(current_user)
    statement = select(PlatformExtensionEntitlement)
    if extension_id:
        statement = statement.where(PlatformExtensionEntitlement.extension_id == extension_id)
    if operator_user_id:
        statement = statement.where(PlatformExtensionEntitlement.operator_user_id == operator_user_id)
    statement = statement.order_by(
        PlatformExtensionEntitlement.extension_id.asc(),
        PlatformExtensionEntitlement.operator_user_id.asc(),
    )
    result = await session.execute(statement)
    items = [_serialize_platform_extension_entitlement(row) for row in result.scalars().all()]
    return ListPlatformExtensionEntitlementsResponse(items=items, total=len(items))


@router.put(
    "/entitlements/{extension_id}/{operator_user_id}",
    response_model=PlatformExtensionEntitlementRecord,
)
async def update_platform_extension_entitlement(
    extension_id: str,
    operator_user_id: str,
    request: UpdatePlatformExtensionEntitlementRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    service: LocalExtensionMarketplaceService = Depends(get_extension_marketplace_service),
) -> PlatformExtensionEntitlementRecord:
    _require_admin_user(current_user)
    catalog_entry = _find_catalog_extension_entry(service=service, extension_id=extension_id)
    if catalog_entry is None:
        raise HTTPException(status_code=404, detail=f"Extension {extension_id!r} was not found in the local catalog.")
    if not operator_user_id:
        raise HTTPException(status_code=400, detail="operator_user_id is required")

    await _ensure_platform_extension_governance(
        session=session,
        extension_id=extension_id,
        updated_by=current_user["user_id"],
    )
    entitlement = await _upsert_platform_extension_entitlement(
        session=session,
        extension_id=extension_id,
        operator_user_id=operator_user_id,
        rights=normalize_platform_extension_entitlement_rights(request.rights.model_dump(mode="json")),
        updated_by=current_user["user_id"],
    )
    serialized = _serialize_platform_extension_entitlement(entitlement)
    await _write_extension_audit_event(
        session=session,
        current_user=current_user,
        change_type="extension_entitlement_update",
        description=(f"Updated extension entitlement for {extension_id!r} and PM {operator_user_id!r}."),
        payload={
            "event_type": "extension_entitlement_update",
            "extension_id": extension_id,
            "operator_user_id": operator_user_id,
            "rights": serialized.rights.model_dump(mode="json"),
            "catalog_version": catalog_entry.version,
        },
    )
    return serialized


@router.delete(
    "/entitlements/{extension_id}/{operator_user_id}",
    response_model=PlatformExtensionEntitlementRecord,
)
async def delete_platform_extension_entitlement(
    extension_id: str,
    operator_user_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> PlatformExtensionEntitlementRecord:
    _require_admin_user(current_user)
    entitlement = await _get_platform_extension_entitlement(
        session=session,
        extension_id=extension_id,
        operator_user_id=operator_user_id,
    )
    if entitlement is None:
        raise HTTPException(status_code=404, detail="Platform extension entitlement not found")

    serialized = _serialize_platform_extension_entitlement(entitlement)
    await session.delete(entitlement)
    await session.flush()
    await _write_extension_audit_event(
        session=session,
        current_user=current_user,
        change_type="extension_entitlement_revoke",
        description=(f"Revoked extension entitlement for {extension_id!r} and PM {operator_user_id!r}."),
        payload={
            "event_type": "extension_entitlement_revoke",
            "extension_id": extension_id,
            "operator_user_id": operator_user_id,
            "rights": serialized.rights.model_dump(mode="json"),
        },
    )
    return serialized


@router.get("/visible-catalog", response_model=ListVisibleExtensionCatalogResponse)
async def list_visible_extension_catalog(
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    service: LocalExtensionMarketplaceService = Depends(get_extension_marketplace_service),
) -> ListVisibleExtensionCatalogResponse:
    governance_by_extension, entitlements_by_extension = await _load_platform_extension_visibility(
        session=session,
    )
    items: list[VisibleExtensionCatalogItem] = []
    current_operator_id = str(current_user.get("user_id") or "")
    for catalog_item in service.list_catalog_entries():
        governance = _serialize_platform_extension_governance_for_catalog(
            extension_id=catalog_item.extension_id,
            governance_by_extension=governance_by_extension,
            entitlements_by_extension=entitlements_by_extension,
        )
        if _platform_extension_is_visible_to_user(
            governance=governance,
            current_user=current_user,
        ):
            entitlement = _find_platform_extension_entitlement_for_operator(
                entitlements=entitlements_by_extension.get(catalog_item.extension_id, []),
                operator_user_id=current_operator_id,
            )
            items.append(
                VisibleExtensionCatalogItem(
                    catalog=ExtensionCatalogRecord.model_validate(catalog_item.model_dump(mode="json")),
                    governance=governance,
                    entitlement=(
                        _serialize_platform_extension_entitlement(entitlement)
                        if entitlement is not None
                        else None
                    ),
                    request_access_required=current_user.get("role") != "admin" and entitlement is None,
                )
            )
    return ListVisibleExtensionCatalogResponse(items=items, total=len(items))


@router.get("/catalog", response_model=ListExtensionCatalogResponse)
async def list_extension_catalog(
    extension_type: Literal["plugin", "skill_pack", "bundle", "blueprint"] | None = Query(
        default=None,
        alias="type",
    ),
    source_type: Literal["built_in", "community_registry", "private_registry", "local_upload"] | None = None,
    trust_tier: TrustTier | None = None,
    installed: bool | None = None,
    enabled: bool | None = None,
    q: str | None = None,
    channel_provider: str | None = None,
    current_user: dict = Depends(get_current_user),
    service: LocalExtensionMarketplaceService = Depends(get_extension_marketplace_service),
) -> ListExtensionCatalogResponse:
    _require_admin_user(current_user)
    source_type_filter = CatalogMarketplaceSourceType(source_type) if source_type is not None else None
    items = service.list_catalog_entries(
        ExtensionCatalogQuery(
            extension_type=extension_type,
            source_type=source_type_filter,
            trust_tier=trust_tier,
            installed=installed,
            enabled=enabled,
            q=q,
            channel_provider=channel_provider,
        )
    )
    api_items = [ExtensionCatalogRecord.model_validate(item.model_dump(mode="json")) for item in items]
    return ListExtensionCatalogResponse(items=api_items, total=len(api_items))


@router.get("/installed", response_model=ListInstalledExtensionsResponse)
async def list_installed_extensions(
    current_user: dict = Depends(get_current_user),
    service: LocalExtensionMarketplaceService = Depends(get_extension_marketplace_service),
) -> ListInstalledExtensionsResponse:
    _require_admin_user(current_user)
    items = [
        InstalledExtensionRecord.model_validate(item.model_dump(mode="json"))
        for item in service.list_installed_extensions()
    ]
    return ListInstalledExtensionsResponse(items=items)


@router.get("/sources", response_model=ListMarketplaceSourcesResponse)
async def list_marketplace_sources(
    current_user: dict = Depends(get_current_user),
    service: LocalExtensionMarketplaceService = Depends(get_extension_marketplace_service),
) -> ListMarketplaceSourcesResponse:
    _require_admin_user(current_user)
    items = [
        MarketplaceSourceRecord.model_validate(
            item.model_dump(
                mode="json",
                exclude={"root_path"},
            )
        )
        for item in service.list_sources()
    ]
    return ListMarketplaceSourcesResponse(items=items)


@router.post("/sources/{source_id}/sync", response_model=SyncMarketplaceSourceResponse)
async def sync_marketplace_source(
    source_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    service: LocalExtensionMarketplaceService = Depends(get_extension_marketplace_service),
) -> SyncMarketplaceSourceResponse:
    _require_admin_user(current_user)
    try:
        result = service.sync_source(source_id)
    except MarketplaceSourceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except MarketplaceSourceSyncError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    await _write_extension_audit_event(
        session=session,
        current_user=current_user,
        change_type="extension_source_sync",
        description=(f"Synced marketplace source {result.source_id!r} with status {result.status!r}."),
        payload={
            "event_type": "extension_source_sync",
            "source_id": result.source_id,
            "accepted": result.accepted,
            "status": result.status,
            "imported_count": result.imported_count,
            "synced_at": result.synced_at.isoformat() if result.synced_at is not None else None,
        },
    )
    return SyncMarketplaceSourceResponse.model_validate(result.model_dump(mode="json"))


@router.post("/install", response_model=InstallExtensionResponse)
async def install_extension(
    request: InstallExtensionRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    service: LocalExtensionMarketplaceService = Depends(get_extension_marketplace_service),
) -> InstallExtensionResponse:
    _require_admin_user(current_user)
    try:
        record = service.install_extension(
            source_id=request.source_id,
            extension_id=request.extension_id,
            version=request.version,
            installed_by=current_user["user_id"],
        )
    except CatalogEntryNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ExtensionInstallationNotAllowedError as exc:
        await _write_extension_policy_gate_event(
            session=session,
            current_user=current_user,
            action="install",
            decision=exc.decision,
            payload={
                "extension_id": request.extension_id,
                "version": request.version,
                "source_id": request.source_id,
            },
        )
        raise HTTPException(status_code=409, detail=exc.decision.model_dump(mode="json")) from exc

    await _write_extension_audit_event(
        session=session,
        current_user=current_user,
        change_type="extension_install",
        description=(
            f"Installed extension {record.extension_id!r} version {record.version!r} "
            f"from source {record.installed_from_source_id!r}."
        ),
        payload={
            "event_type": "extension_install",
            "extension_id": record.extension_id,
            "version": record.version,
            "source_id": record.installed_from_source_id,
            "source_type": record.installed_from_source_type,
            "enabled": record.enabled,
        },
    )

    return InstallExtensionResponse(
        extension_id=record.extension_id,
        version=record.version,
        install_state=_serialize_install_state(record.install_state.value),
    )


@router.post("/{extension_id}/enable", response_model=SetExtensionEnabledResponse)
async def set_extension_enabled(
    extension_id: str,
    request: SetExtensionEnabledRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    service: LocalExtensionMarketplaceService = Depends(get_extension_marketplace_service),
    workspace: Path = Depends(get_workspace),
) -> SetExtensionEnabledResponse:
    _require_admin_user(current_user)
    try:
        record, _decision = service.set_enabled(
            extension_id=extension_id,
            enabled=request.enabled,
        )
    except InstalledExtensionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except CatalogEntryNotFoundError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ExtensionEnablementNotAllowedError as exc:
        await _write_extension_policy_gate_event(
            session=session,
            current_user=current_user,
            action="enable",
            decision=exc.decision,
            payload={
                "extension_id": extension_id,
                "enabled": request.enabled,
            },
        )
        raise HTTPException(status_code=409, detail=exc.decision.model_dump(mode="json")) from exc

    activation_payload: dict[str, object] = {}
    if not record.enabled:
        disabled_projects = await _disable_extension_assignments(session=session, extension_id=extension_id)
        activation_payload["disabled_assignment_projects"] = sorted(disabled_projects)
        activation_payload["activation_sync"] = [
            _serialize_activation_sync_result(
                await sync_extension_managed_skills_for_project(
                    session=session,
                    workspace=workspace,
                    service=service,
                    project_id=project_id,
                )
            )
            for project_id in sorted(disabled_projects)
        ]

    await _write_extension_audit_event(
        session=session,
        current_user=current_user,
        change_type="extension_enable",
        description=(
            f"{'Enabled' if record.enabled else 'Disabled'} extension "
            f"{record.extension_id!r} version {record.version!r}."
        ),
        payload={
            "event_type": "extension_enable",
            "extension_id": record.extension_id,
            "version": record.version,
            "enabled": record.enabled,
            "install_state": record.install_state,
            **activation_payload,
        },
    )

    return SetExtensionEnabledResponse(
        extension_id=record.extension_id,
        version=record.version,
        install_state=_serialize_install_state(record.install_state.value),
        enabled=record.enabled,
    )


@router.delete("/{extension_id}", response_model=SetExtensionEnabledResponse)
async def remove_extension(
    extension_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    service: LocalExtensionMarketplaceService = Depends(get_extension_marketplace_service),
    workspace: Path = Depends(get_workspace),
) -> SetExtensionEnabledResponse:
    _require_admin_user(current_user)
    try:
        record = service.remove_extension(extension_id=extension_id)
    except InstalledExtensionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    disabled_projects = await _disable_extension_assignments(session=session, extension_id=extension_id)
    activation_sync = [
        _serialize_activation_sync_result(
            await sync_extension_managed_skills_for_project(
                session=session,
                workspace=workspace,
                service=service,
                project_id=project_id,
            )
        )
        for project_id in sorted(disabled_projects)
    ]

    await _write_extension_audit_event(
        session=session,
        current_user=current_user,
        change_type="extension_remove",
        description=(
            f"Removed extension {record.extension_id!r} version {record.version!r} "
            f"and disabled assignments in {len(disabled_projects)} project(s)."
        ),
        payload={
            "event_type": "extension_remove",
            "extension_id": record.extension_id,
            "version": record.version,
            "enabled": record.enabled,
            "install_state": record.install_state,
            "disabled_assignment_projects": sorted(disabled_projects),
            "activation_sync": activation_sync,
        },
    )

    return SetExtensionEnabledResponse(
        extension_id=record.extension_id,
        version=record.version,
        install_state=_serialize_install_state(record.install_state.value),
        enabled=record.enabled,
    )


@router.post("/assign", response_model=ProjectExtensionAssignment)
async def assign_extension(
    request: AssignExtensionRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    service: LocalExtensionMarketplaceService = Depends(get_extension_marketplace_service),
    workspace: Path = Depends(get_workspace),
) -> ProjectExtensionAssignment:
    await _get_project_for_user(
        request.project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Extension assignments",
    )
    if request.assignment_type == "agent":
        assert request.agent_id is not None
        await _get_agent_for_project(
            agent_id=request.agent_id,
            project_id=request.project_id,
            session=session,
        )
    authorization_decision = await _require_pm_assignment_authorization(
        session=session,
        current_user=current_user,
        project_id=request.project_id,
        extension_id=request.extension_id,
    )
    if authorization_decision is not None:
        await _write_extension_policy_gate_event(
            session=session,
            current_user=current_user,
            action="assign",
            decision=authorization_decision,
            payload={
                "extension_id": request.extension_id,
                "version": request.version,
                "assignment_type": request.assignment_type,
                "project_id": request.project_id,
                "agent_id": request.agent_id,
            },
        )
        raise HTTPException(status_code=403, detail=authorization_decision.model_dump(mode="json"))

    installed = next(
        (item for item in service.list_installed_extensions() if item.extension_id == request.extension_id),
        None,
    )
    if installed is None:
        decision = PolicyDecision.deny(
            reason=(
                f"Extension {request.extension_id!r} must be installed before {request.assignment_type} assignment."
            ),
            rule_id="extension.assignment.install_state",
        )
        await _write_extension_policy_gate_event(
            session=session,
            current_user=current_user,
            action="assign",
            decision=decision,
            payload={
                "extension_id": request.extension_id,
                "version": request.version,
                "assignment_type": request.assignment_type,
                "project_id": request.project_id,
                "agent_id": request.agent_id,
            },
        )
        raise HTTPException(
            status_code=409,
            detail=decision.model_dump(mode="json"),
        )
    try:
        manifest = service.get_installed_manifest(request.extension_id)
    except (CatalogEntryNotFoundError, InstalledExtensionNotFoundError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    decision = extension_assignment_decision(
        manifest,
        record=installed,
        requested_version=request.version,
        assignment_type=request.assignment_type,
    )
    if not decision.allow:
        await _write_extension_policy_gate_event(
            session=session,
            current_user=current_user,
            action="assign",
            decision=decision,
            payload={
                "extension_id": request.extension_id,
                "version": request.version,
                "assignment_type": request.assignment_type,
                "project_id": request.project_id,
                "agent_id": request.agent_id,
            },
        )
        raise HTTPException(status_code=409, detail=decision.model_dump(mode="json"))

    target_agent_id = request.agent_id or ""
    result = await session.execute(
        select(ExtensionAssignment).where(
            ExtensionAssignment.project_id == request.project_id,
            ExtensionAssignment.extension_id == request.extension_id,
            ExtensionAssignment.assignment_type == request.assignment_type,
            ExtensionAssignment.agent_id == target_agent_id,
        )
    )
    assignment = result.scalars().first()
    assigned_at = datetime.now(UTC).replace(tzinfo=None, microsecond=0)

    if assignment is None:
        assignment = ExtensionAssignment(
            project_id=request.project_id,
            extension_id=request.extension_id,
            version=request.version,
            assignment_type=request.assignment_type,
            agent_id=target_agent_id,
            enabled=True,
            assigned_by=current_user["user_id"],
            assigned_at=assigned_at,
        )
        session.add(assignment)
    else:
        assignment_row = _as_extension_assignment_row(assignment)
        assignment_row.version = request.version
        assignment_row.enabled = True
        assignment_row.assigned_by = current_user["user_id"]
        assignment_row.assigned_at = assigned_at

    activation_sync = _serialize_activation_sync_result(
        await sync_extension_managed_skills_for_project(
            session=session,
            workspace=workspace,
            service=service,
            project_id=request.project_id,
        )
    )
    await _write_extension_audit_event(
        session=session,
        current_user=current_user,
        change_type="extension_assign",
        description=(
            f"Assigned extension {request.extension_id!r} to "
            f"{request.assignment_type} target in project {request.project_id!r}."
        ),
        payload={
            "event_type": "extension_assign",
            "extension_id": request.extension_id,
            "version": request.version,
            "assignment_type": request.assignment_type,
            "project_id": request.project_id,
            "agent_id": request.agent_id,
            "activation_sync": activation_sync,
        },
    )
    return _serialize_assignment(assignment)


@router.post("/assign/version", response_model=UpdateExtensionAssignmentVersionResponse)
async def update_extension_assignment_version(
    request: UpdateExtensionAssignmentVersionRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    service: LocalExtensionMarketplaceService = Depends(get_extension_marketplace_service),
    workspace: Path = Depends(get_workspace),
) -> UpdateExtensionAssignmentVersionResponse:
    await _get_project_for_user(
        request.project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Extension assignment version updates",
    )
    target = await _resolve_extension_assignment_target(
        session=session,
        project_id=request.project_id,
        assignment_type=request.assignment_type,
        agent_id=request.agent_id,
    )

    result = await session.execute(
        select(ExtensionAssignment).where(
            ExtensionAssignment.project_id == request.project_id,
            ExtensionAssignment.extension_id == request.extension_id,
            ExtensionAssignment.assignment_type == request.assignment_type,
            ExtensionAssignment.agent_id == (request.agent_id or ""),
            ExtensionAssignment.enabled.is_(True),
        )
    )
    assignment = result.scalars().first()
    if assignment is None:
        raise HTTPException(
            status_code=404,
            detail=(
                f"Extension {request.extension_id!r} is not assigned to the requested "
                f"{request.assignment_type} target in project {request.project_id!r}."
            ),
        )

    assignment_row = _as_extension_assignment_row(assignment)
    installed = next(
        (item for item in service.list_installed_extensions() if item.extension_id == request.extension_id),
        None,
    )
    if installed is None:
        decision = PolicyDecision.deny(
            reason=(f"Extension {request.extension_id!r} must be installed before its assigned version can change."),
            rule_id="extension.assignment.install_state",
        )
        await _write_extension_policy_gate_event(
            session=session,
            current_user=current_user,
            action="update_version",
            decision=decision,
            payload={
                "extension_id": request.extension_id,
                "project_id": request.project_id,
                "assignment_type": request.assignment_type,
                "agent_id": request.agent_id,
                "requested_version": request.target_version,
                "current_version": assignment_row.version,
            },
        )
        raise HTTPException(status_code=409, detail=decision.model_dump(mode="json"))

    authorization_decision = await _require_pm_version_authorization(
        session=session,
        current_user=current_user,
        project_id=request.project_id,
        extension_id=request.extension_id,
        current_version=assignment_row.version,
        requested_version=request.target_version,
        installed_version=installed.version,
    )
    if authorization_decision is not None:
        await _write_extension_policy_gate_event(
            session=session,
            current_user=current_user,
            action="update_version",
            decision=authorization_decision,
            payload={
                "extension_id": request.extension_id,
                "project_id": request.project_id,
                "assignment_type": request.assignment_type,
                "agent_id": request.agent_id,
                "requested_version": request.target_version,
                "current_version": assignment_row.version,
                "installed_version": installed.version,
            },
        )
        raise HTTPException(status_code=403, detail=authorization_decision.model_dump(mode="json"))

    try:
        manifest = service.get_installed_manifest(request.extension_id)
    except (CatalogEntryNotFoundError, InstalledExtensionNotFoundError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    decision = extension_assignment_decision(
        manifest,
        record=installed,
        requested_version=request.target_version,
        assignment_type=request.assignment_type,
    )
    if not decision.allow:
        await _write_extension_policy_gate_event(
            session=session,
            current_user=current_user,
            action="update_version",
            decision=decision,
            payload={
                "extension_id": request.extension_id,
                "project_id": request.project_id,
                "assignment_type": request.assignment_type,
                "agent_id": request.agent_id,
                "requested_version": request.target_version,
                "current_version": assignment_row.version,
                "installed_version": installed.version,
            },
        )
        raise HTTPException(status_code=409, detail=decision.model_dump(mode="json"))

    affected_local_copies = _list_extension_local_copies_for_target(
        project_id=request.project_id,
        workspace=workspace,
        extension_id=request.extension_id,
        target=target,
    )
    if (
        request.target_version != assignment_row.version
        and request.conflict_action is None
        and any(item.local_state == "dirty" for item in affected_local_copies)
    ):
        return UpdateExtensionAssignmentVersionResponse(
            project_id=request.project_id,
            extension_id=request.extension_id,
            assignment_type=request.assignment_type,
            agent_id=request.agent_id,
            target_agent_id=target.target_agent_id,
            target_agent_role=target.target_agent_role,
            group_id=target.group_id,
            previous_version=assignment_row.version,
            version=assignment_row.version,
            installed_version=installed.version,
            status="conflict",
            message=(
                f"Extension {request.extension_id!r} has dirty project-local copies on target "
                f"{target.target_agent_id}. Review or confirm the version update before continuing."
            ),
            affected_local_copies=affected_local_copies,
            supported_conflict_actions=["cancel", "overwrite"],
        )

    if assignment_row.version == request.target_version:
        return UpdateExtensionAssignmentVersionResponse(
            project_id=request.project_id,
            extension_id=request.extension_id,
            assignment_type=request.assignment_type,
            agent_id=request.agent_id,
            target_agent_id=target.target_agent_id,
            target_agent_role=target.target_agent_role,
            group_id=target.group_id,
            previous_version=assignment_row.version,
            version=assignment_row.version,
            installed_version=installed.version,
            status="already_at_version",
            message=(
                f"Extension {request.extension_id!r} is already pinned to version "
                f"{assignment_row.version!r} for target {target.target_agent_id}."
            ),
            affected_local_copies=affected_local_copies,
        )

    previous_version = assignment_row.version
    assignment_row.version = request.target_version
    assignment_row.assigned_by = current_user["user_id"]
    assignment_row.assigned_at = datetime.now(UTC).replace(tzinfo=None, microsecond=0)

    activation_sync = _serialize_activation_sync_result(
        await sync_extension_managed_skills_for_project(
            session=session,
            workspace=workspace,
            service=service,
            project_id=request.project_id,
        )
    )
    refreshed_local_copies = _list_extension_local_copies_for_target(
        project_id=request.project_id,
        workspace=workspace,
        extension_id=request.extension_id,
        target=target,
    )
    await _write_extension_audit_event(
        session=session,
        current_user=current_user,
        change_type="extension_version_update",
        description=(
            f"Updated extension {request.extension_id!r} from version {previous_version!r} "
            f"to {request.target_version!r} for target {target.target_agent_id!r}."
        ),
        payload={
            "event_type": "extension_version_update",
            "project_id": request.project_id,
            "extension_id": request.extension_id,
            "assignment_type": request.assignment_type,
            "agent_id": request.agent_id,
            "target_agent_id": target.target_agent_id,
            "target_agent_role": target.target_agent_role,
            "group_id": target.group_id,
            "previous_version": previous_version,
            "version": request.target_version,
            "installed_version": installed.version,
            "conflict_action": request.conflict_action,
            "affected_local_copies": [
                {
                    "name": item.name,
                    "version": item.version,
                    "local_path": item.local_path,
                    "local_state": item.local_state,
                }
                for item in refreshed_local_copies
            ],
            "activation_sync": activation_sync,
        },
    )
    return UpdateExtensionAssignmentVersionResponse(
        project_id=request.project_id,
        extension_id=request.extension_id,
        assignment_type=request.assignment_type,
        agent_id=request.agent_id,
        target_agent_id=target.target_agent_id,
        target_agent_role=target.target_agent_role,
        group_id=target.group_id,
        previous_version=previous_version,
        version=request.target_version,
        installed_version=installed.version,
        status="updated",
        message=(
            f"Extension {request.extension_id!r} now uses version {request.target_version!r} "
            f"for target {target.target_agent_id}."
        ),
        affected_local_copies=refreshed_local_copies,
    )


@router.post("/unassign", response_model=ProjectExtensionAssignment)
async def unassign_extension(
    request: UnassignExtensionRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    service: LocalExtensionMarketplaceService = Depends(get_extension_marketplace_service),
    workspace: Path = Depends(get_workspace),
) -> ProjectExtensionAssignment:
    await _get_project_for_user(
        request.project_id,
        current_user,
        session,
        access_mode="mutate",
        operation="Extension unassignment",
    )
    if request.assignment_type == "agent":
        assert request.agent_id is not None
        await _get_agent_for_project(
            agent_id=request.agent_id,
            project_id=request.project_id,
            session=session,
        )

    assignment = await _get_extension_assignment(
        session=session,
        project_id=request.project_id,
        extension_id=request.extension_id,
        assignment_type=request.assignment_type,
        agent_id=request.agent_id,
    )
    if assignment is None:
        raise HTTPException(status_code=404, detail="Extension assignment not found")

    assignment_row = _as_extension_assignment_row(assignment)
    assignment_row.enabled = False

    activation_sync = _serialize_activation_sync_result(
        await sync_extension_managed_skills_for_project(
            session=session,
            workspace=workspace,
            service=service,
            project_id=request.project_id,
        )
    )
    await _write_extension_audit_event(
        session=session,
        current_user=current_user,
        change_type="extension_unassign",
        description=(
            f"Revoked extension {request.extension_id!r} from "
            f"{request.assignment_type} target in project {request.project_id!r}."
        ),
        payload={
            "event_type": "extension_unassign",
            "extension_id": request.extension_id,
            "version": assignment_row.version,
            "assignment_type": request.assignment_type,
            "project_id": request.project_id,
            "agent_id": request.agent_id,
            "activation_sync": activation_sync,
        },
    )
    return _serialize_assignment(assignment)


async def _get_project_for_user(
    project_id: str,
    current_user: dict,
    session: AsyncSession,
    *,
    access_mode: Literal["read", "mutate"] = "read",
    operation: str = "This action",
) -> Project:
    project = await session.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    if current_user["role"] != "admin" and project.pm_user_id != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="Access denied")
    if access_mode == "mutate" and project.status == "archived":
        _raise_archived_project_read_only(project_id=project.id, operation=operation)
    return project


async def _get_agent_for_project(
    *,
    agent_id: str,
    project_id: str,
    session: AsyncSession,
) -> Agent:
    agent = await session.get(Agent, agent_id)
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found")
    agent_row = cast(_AgentRow, agent)
    if agent_row.project_id != project_id:
        raise HTTPException(status_code=404, detail="Agent not found")
    return agent


def _require_admin_user(current_user: dict) -> None:
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Only admins may manage platform extension governance")


def _find_catalog_extension_entry(
    *,
    service: LocalExtensionMarketplaceService,
    extension_id: str,
):
    return next((item for item in service.list_catalog_entries() if item.extension_id == extension_id), None)


def _validate_platform_extension_visibility(value: str) -> PlatformExtensionVisibility:
    if value in {"hidden", "internal", "published"}:
        return cast(PlatformExtensionVisibility, value)
    raise ValueError(f"Unsupported platform extension visibility: {value!r}")


async def _load_platform_extension_visibility(
    *,
    session: AsyncSession,
) -> tuple[dict[str, _PlatformExtensionGovernanceRow], dict[str, list[PlatformExtensionEntitlement]]]:
    governance_result = await session.execute(select(PlatformExtensionGovernance))
    governance_rows = [
        _as_platform_extension_governance_row(row)
        for row in governance_result.scalars().all()
    ]

    entitlement_result = await session.execute(select(PlatformExtensionEntitlement))
    entitlements_by_extension: dict[str, list[PlatformExtensionEntitlement]] = {}
    for row in entitlement_result.scalars().all():
        entitlement = _as_platform_extension_entitlement_row(row)
        entitlements_by_extension.setdefault(entitlement.extension_id, []).append(row)

    return (
        {row.extension_id: row for row in governance_rows},
        entitlements_by_extension,
    )


def _serialize_platform_extension_governance_for_catalog(
    *,
    extension_id: str,
    governance_by_extension: dict[str, _PlatformExtensionGovernanceRow],
    entitlements_by_extension: dict[str, list[PlatformExtensionEntitlement]],
) -> PlatformExtensionGovernanceRecord:
    entitled_operator_user_ids = sorted(
        _as_platform_extension_entitlement_row(entitlement).operator_user_id
        for entitlement in entitlements_by_extension.get(extension_id, [])
    )
    governance = governance_by_extension.get(extension_id)
    if governance is None:
        return PlatformExtensionGovernanceRecord(
            extension_id=extension_id,
            visibility="hidden",
            entitled_operator_user_ids=entitled_operator_user_ids,
            created_at=None,
            updated_at=None,
            updated_by=None,
        )
    return PlatformExtensionGovernanceRecord(
        extension_id=extension_id,
        visibility=_validate_platform_extension_visibility(governance.visibility),
        entitled_operator_user_ids=entitled_operator_user_ids,
        created_at=governance.created_at,
        updated_at=governance.updated_at,
        updated_by=governance.updated_by,
    )


def _platform_extension_is_visible_to_user(
    *,
    governance: PlatformExtensionGovernanceRecord,
    current_user: dict,
) -> bool:
    if current_user.get("role") == "admin":
        return True
    return governance.visibility in {"internal", "published"}


def _serialize_platform_extension_entitlement(
    entitlement: PlatformExtensionEntitlement,
) -> PlatformExtensionEntitlementRecord:
    row = _as_platform_extension_entitlement_row(entitlement)
    return PlatformExtensionEntitlementRecord(
        extension_id=row.extension_id,
        operator_user_id=row.operator_user_id,
        rights=PlatformExtensionEntitlementRights(
            can_assign=row.can_assign,
            can_edit_local_copy=row.can_edit_local_copy,
            can_pin_version=row.can_pin_version,
            can_upgrade_version=row.can_upgrade_version,
            can_override_source=row.can_override_source,
            can_promote_shared=row.can_promote_shared,
        ),
        created_at=row.created_at,
        updated_at=row.updated_at,
        updated_by=row.updated_by,
    )


def _find_platform_extension_entitlement_for_operator(
    *,
    entitlements: list[PlatformExtensionEntitlement],
    operator_user_id: str,
) -> PlatformExtensionEntitlement | None:
    for entitlement in entitlements:
        if _as_platform_extension_entitlement_row(entitlement).operator_user_id == operator_user_id:
            return entitlement
    return None


def _admin_implicit_platform_extension_entitlement(
    *,
    extension_id: str,
    operator_user_id: str,
) -> PlatformExtensionEntitlement:
    now = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
    return PlatformExtensionEntitlement(
        extension_id=extension_id,
        operator_user_id=operator_user_id,
        can_assign=True,
        can_edit_local_copy=True,
        can_pin_version=True,
        can_upgrade_version=True,
        can_override_source=True,
        can_promote_shared=True,
        created_at=now,
        updated_at=now,
        updated_by="system",
    )


def _entitlement_rights_from_row(
    entitlement: PlatformExtensionEntitlement,
) -> PolicyPlatformExtensionEntitlementRights:
    row = _as_platform_extension_entitlement_row(entitlement)
    return normalize_platform_extension_entitlement_rights(
        {
            "can_assign": row.can_assign,
            "can_edit_local_copy": row.can_edit_local_copy,
            "can_pin_version": row.can_pin_version,
            "can_upgrade_version": row.can_upgrade_version,
            "can_override_source": row.can_override_source,
            "can_promote_shared": row.can_promote_shared,
        }
    )


async def _get_platform_extension_governance(
    *,
    session: AsyncSession,
    extension_id: str,
) -> PlatformExtensionGovernance | None:
    result = await session.execute(
        select(PlatformExtensionGovernance).where(
            PlatformExtensionGovernance.extension_id == extension_id,
        )
    )
    return result.scalars().first()


async def _ensure_platform_extension_governance(
    *,
    session: AsyncSession,
    extension_id: str,
    updated_by: str,
) -> PlatformExtensionGovernance:
    governance = await _get_platform_extension_governance(session=session, extension_id=extension_id)
    if governance is not None:
        return governance
    governance = PlatformExtensionGovernance(
        extension_id=extension_id,
        visibility="hidden",
        updated_by=updated_by,
    )
    session.add(governance)
    await session.flush()
    return governance


async def _list_platform_extension_entitlements(
    *,
    session: AsyncSession,
    extension_id: str,
) -> list[PlatformExtensionEntitlement]:
    result = await session.execute(
        select(PlatformExtensionEntitlement).where(
            PlatformExtensionEntitlement.extension_id == extension_id,
        )
    )
    return list(result.scalars().all())


async def _get_platform_extension_entitlement(
    *,
    session: AsyncSession,
    extension_id: str,
    operator_user_id: str,
) -> PlatformExtensionEntitlement | None:
    result = await session.execute(
        select(PlatformExtensionEntitlement).where(
            PlatformExtensionEntitlement.extension_id == extension_id,
            PlatformExtensionEntitlement.operator_user_id == operator_user_id,
        )
    )
    return result.scalars().first()


async def _upsert_platform_extension_entitlement(
    *,
    session: AsyncSession,
    extension_id: str,
    operator_user_id: str,
    rights: PolicyPlatformExtensionEntitlementRights,
    updated_by: str,
) -> PlatformExtensionEntitlement:
    entitlement = await _get_platform_extension_entitlement(
        session=session,
        extension_id=extension_id,
        operator_user_id=operator_user_id,
    )
    updated_at = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
    if entitlement is None:
        entitlement = PlatformExtensionEntitlement(
            extension_id=extension_id,
            operator_user_id=operator_user_id,
            can_assign=rights.can_assign,
            can_edit_local_copy=rights.can_edit_local_copy,
            can_pin_version=rights.can_pin_version,
            can_upgrade_version=rights.can_upgrade_version,
            can_override_source=rights.can_override_source,
            can_promote_shared=rights.can_promote_shared,
            created_at=updated_at,
            updated_at=updated_at,
            updated_by=updated_by,
        )
        session.add(entitlement)
    else:
        row = _as_platform_extension_entitlement_row(entitlement)
        row.can_assign = rights.can_assign
        row.can_edit_local_copy = rights.can_edit_local_copy
        row.can_pin_version = rights.can_pin_version
        row.can_upgrade_version = rights.can_upgrade_version
        row.can_override_source = rights.can_override_source
        row.can_promote_shared = rights.can_promote_shared
        row.updated_at = updated_at
        row.updated_by = updated_by
    await session.flush()
    return entitlement


async def _upsert_platform_extension_governance(
    *,
    session: AsyncSession,
    extension_id: str,
    visibility: PlatformExtensionVisibility,
    entitled_operator_user_ids: list[str],
    updated_by: str,
) -> PlatformExtensionGovernanceRecord:
    unique_entitlements = sorted({user_id for user_id in entitled_operator_user_ids if user_id})
    governance = await _get_platform_extension_governance(session=session, extension_id=extension_id)
    if governance is None:
        governance = PlatformExtensionGovernance(
            extension_id=extension_id,
            visibility=visibility,
            updated_by=updated_by,
        )
        session.add(governance)
        await session.flush()
    else:
        row = _as_platform_extension_governance_row(governance)
        row.visibility = visibility
        row.updated_by = updated_by

    existing_entitlements = await _list_platform_extension_entitlements(
        session=session,
        extension_id=extension_id,
    )
    existing_by_user = {
        _as_platform_extension_entitlement_row(entitlement).operator_user_id: entitlement
        for entitlement in existing_entitlements
    }
    for operator_user_id, entitlement in existing_by_user.items():
        if operator_user_id not in unique_entitlements:
            await session.delete(entitlement)

    for operator_user_id in unique_entitlements:
        entitlement = existing_by_user.get(operator_user_id)
        if entitlement is None:
            session.add(
                PlatformExtensionEntitlement(
                    extension_id=extension_id,
                    operator_user_id=operator_user_id,
                    can_assign=True,
                    can_edit_local_copy=True,
                    can_pin_version=True,
                    can_upgrade_version=True,
                    can_override_source=False,
                    can_promote_shared=False,
                    updated_by=updated_by,
                )
            )
        else:
            entitlement_row = _as_platform_extension_entitlement_row(entitlement)
            entitlement_row.updated_by = updated_by

    await session.flush()
    return PlatformExtensionGovernanceRecord(
        extension_id=extension_id,
        visibility=visibility,
        entitled_operator_user_ids=unique_entitlements,
        created_at=_as_platform_extension_governance_row(governance).created_at,
        updated_at=_as_platform_extension_governance_row(governance).updated_at,
        updated_by=updated_by,
    )


async def _get_extension_assignment(
    *,
    session: AsyncSession,
    project_id: str,
    extension_id: str,
    assignment_type: str,
    agent_id: str | None,
) -> ExtensionAssignment | None:
    target_agent_id = agent_id or ""
    result = await session.execute(
        select(ExtensionAssignment).where(
            ExtensionAssignment.project_id == project_id,
            ExtensionAssignment.extension_id == extension_id,
            ExtensionAssignment.assignment_type == assignment_type,
            ExtensionAssignment.agent_id == target_agent_id,
        )
    )
    return result.scalars().first()


async def _list_project_extension_assignments(
    *,
    session: AsyncSession,
    project_id: str,
) -> tuple[ExtensionAssignment, ...]:
    result = await session.execute(
        select(ExtensionAssignment)
        .where(
            ExtensionAssignment.project_id == project_id,
            ExtensionAssignment.enabled.is_(True),
        )
        .order_by(
            ExtensionAssignment.assignment_type.asc(),
            ExtensionAssignment.assigned_at.asc(),
            ExtensionAssignment.extension_id.asc(),
        )
    )
    return tuple(result.scalars().all())


def _serialize_assignment(assignment: ExtensionAssignment) -> ProjectExtensionAssignment:
    assignment_row = _as_extension_assignment_row(assignment)
    return ProjectExtensionAssignment(
        project_id=assignment_row.project_id,
        extension_id=assignment_row.extension_id,
        version=assignment_row.version,
        assignment_type=_serialize_assignment_type(assignment_row.assignment_type),
        agent_id=assignment_row.agent_id or None,
        enabled=assignment_row.enabled,
        assigned_at=assignment_row.assigned_at,
        assigned_by=assignment_row.assigned_by,
    )


async def _require_pm_assignment_authorization(
    *,
    session: AsyncSession,
    current_user: dict,
    project_id: str,
    extension_id: str,
) -> PolicyDecision | None:
    del project_id
    if current_user.get("role") != "pm":
        return None
    entitlement = await _get_platform_extension_entitlement(
        session=session,
        extension_id=extension_id,
        operator_user_id=str(current_user.get("user_id") or ""),
    )
    if entitlement is None:
        return PolicyDecision.deny(
            reason=(
                f"PM assignment is blocked because extension {extension_id!r} is not entitled "
                f"for PM {current_user.get('user_id')!r}."
            ),
            rule_id="extension.entitlement.missing",
        )
    governance = await _get_platform_extension_governance(session=session, extension_id=extension_id)
    if governance is None or _validate_platform_extension_visibility(
        _as_platform_extension_governance_row(governance).visibility,
    ) == "hidden":
        return PolicyDecision.deny(
            reason=(
                f"PM assignment is blocked because extension {extension_id!r} is not platform-visible "
                "to PM users."
            ),
            rule_id="extension.visibility.hidden",
        )
    rights = _entitlement_rights_from_row(entitlement)
    if rights.can_assign:
        return None
    return PolicyDecision.deny(
        reason=(
            f"PM assignment is blocked because extension {extension_id!r} is not assignable under the "
            "current PM entitlement."
        ),
        rule_id="extension.entitlement.assign_denied",
    )


async def _require_pm_version_authorization(
    *,
    session: AsyncSession,
    current_user: dict,
    project_id: str,
    extension_id: str,
    current_version: str,
    requested_version: str,
    installed_version: str,
) -> PolicyDecision | None:
    del project_id
    if current_user.get("role") != "pm":
        return None
    entitlement = await _get_platform_extension_entitlement(
        session=session,
        extension_id=extension_id,
        operator_user_id=str(current_user.get("user_id") or ""),
    )
    if entitlement is None:
        return PolicyDecision.deny(
            reason=(
                f"PM version changes are blocked because extension {extension_id!r} is not entitled "
                f"for PM {current_user.get('user_id')!r}."
            ),
            rule_id="extension.entitlement.missing",
        )
    governance = await _get_platform_extension_governance(session=session, extension_id=extension_id)
    if governance is None or _validate_platform_extension_visibility(
        _as_platform_extension_governance_row(governance).visibility,
    ) == "hidden":
        return PolicyDecision.deny(
            reason=(
                f"PM version changes are blocked because extension {extension_id!r} is not platform-visible "
                "to PM users."
            ),
            rule_id="extension.visibility.hidden",
        )
    rights = _entitlement_rights_from_row(entitlement)
    if requested_version != installed_version and not rights.can_override_source:
        return PolicyDecision.deny(
            reason=(
                f"PM version changes for extension {extension_id!r} may only target the currently installed "
                f"version {installed_version!r}. Source override remains admin-only."
            ),
            rule_id="extension.entitlement.source_override_denied",
        )
    if requested_version == current_version:
        if rights.can_pin_version:
            return None
        return PolicyDecision.deny(
            reason=(
                f"PM version pinning is blocked because extension {extension_id!r} does not allow pin actions "
                "under the current PM entitlement."
            ),
            rule_id="extension.entitlement.pin_denied",
        )
    if rights.can_upgrade_version:
        return None
    return PolicyDecision.deny(
        reason=(
            f"PM upgrades are blocked because extension {extension_id!r} does not allow version upgrades "
            "under the current PM entitlement."
        ),
        rule_id="extension.entitlement.upgrade_denied",
    )


async def _resolve_extension_assignment_target(
    *,
    session: AsyncSession,
    project_id: str,
    assignment_type: Literal["project", "agent"],
    agent_id: str | None,
) -> _ExtensionTargetContext:
    if assignment_type == "project":
        return _ExtensionTargetContext(
            target_agent_id=f"keeper:{project_id}",
            target_agent_role="keeper",
        )
    if not agent_id:
        raise HTTPException(status_code=400, detail="agent_id is required for agent assignments.")
    agent = await _get_agent_for_project(agent_id=agent_id, project_id=project_id, session=session)
    agent_row = _as_agent_target_row(agent)
    if agent_row.role == "keeper":
        return _ExtensionTargetContext(
            target_agent_id=agent_row.id,
            target_agent_role="keeper",
        )
    if agent_row.role != "scout":
        raise HTTPException(
            status_code=400,
            detail="Extension assignment version updates are only supported for Keeper and Scout targets.",
        )
    return _ExtensionTargetContext(
        target_agent_id=agent_row.id,
        target_agent_role="scout",
        group_id=agent_row.group_id,
    )


def _list_extension_local_copies_for_target(
    *,
    project_id: str,
    workspace: Path,
    extension_id: str,
    target: _ExtensionTargetContext,
) -> list[InstalledSkillAssignmentInfo]:
    project_root = workspace / project_id
    backfill_service = InstalledSkillBackfillService(project_root)
    if target.target_agent_role == "keeper":
        backfill_service.backfill_keeper_assignments()
        raw_entries = load_project_config(project_id, workspace=workspace).get("keeper", {}).get("installed_skills", [])
    else:
        if not target.group_id:
            return []
        backfill_service.backfill_scout_assignments(
            group_id=target.group_id,
            target_agent_id=target.target_agent_id,
        )
        raw_entries = load_group_config(
            project_id,
            target.group_id,
            workspace=workspace,
        ).get("installed_skills", [])

    assignments = _serialize_installed_skill_assignments(
        raw_entries,
        project_root=project_root,
    )
    return [item for item in assignments if extension_id in item.managed_by_extensions]


async def _disable_extension_assignments(
    *,
    session: AsyncSession,
    extension_id: str,
) -> set[str]:
    result = await session.execute(
        select(ExtensionAssignment).where(
            ExtensionAssignment.extension_id == extension_id,
            ExtensionAssignment.enabled.is_(True),
        )
    )
    assignments = list(result.scalars().all())
    affected_project_ids: set[str] = set()
    for assignment in assignments:
        assignment_row = _as_extension_assignment_row(assignment)
        assignment_row.enabled = False
        affected_project_ids.add(assignment_row.project_id)
    return affected_project_ids


async def _write_extension_audit_event(
    *,
    session: AsyncSession,
    current_user: dict,
    change_type: str,
    description: str,
    payload: dict[str, object],
    status: str = "applied",
) -> None:
    session.add(
        AgentChange(
            project_id=None,
            agent_id=_EXTENSIONS_AUDIT_AGENT_ID,
            change_type=change_type,
            description=description,
            diff_content=_serialize_audit_payload(
                {
                    **payload,
                    "actor_role": current_user["role"],
                    "actor_user_id": current_user["user_id"],
                }
            ),
            triggered_by=current_user["role"],
            status=status,
        )
    )
    await session.commit()


async def _write_extension_policy_gate_event(
    *,
    session: AsyncSession,
    current_user: dict,
    action: str,
    decision: PolicyDecision,
    payload: dict[str, object],
) -> None:
    audit_status = "pending_review" if decision.effect == PolicyEffect.REQUIRE_APPROVAL else "rejected"
    await _write_extension_audit_event(
        session=session,
        current_user=current_user,
        change_type="extension_policy_gate",
        description=(
            f"Blocked extension {action} action with policy effect {decision.effect.value!r} "
            f"under rule {decision.rule_id!r}."
        ),
        payload={
            "event_type": "extension_policy_gate",
            "action": action,
            "effect": decision.effect.value,
            "reason": decision.reason,
            "rule_id": decision.rule_id,
            **payload,
        },
        status=audit_status,
    )


def _serialize_audit_payload(payload: dict[str, object]) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)[:2000]


def _serialize_activation_sync_result(result) -> dict[str, object]:
    return {
        "project_id": result.project_id,
        "keeper": {
            "target_kind": result.keeper.target_kind,
            "target_id": result.keeper.target_id,
            "added_skills": list(result.keeper.added_skills),
            "updated_skills": list(result.keeper.updated_skills),
            "removed_skills": list(result.keeper.removed_skills),
            "skipped_manual_skills": list(result.keeper.skipped_manual_skills),
            "active_managed_skills": list(result.keeper.active_managed_skills),
        },
        "scouts": [
            {
                "target_kind": item.target_kind,
                "target_id": item.target_id,
                "added_skills": list(item.added_skills),
                "updated_skills": list(item.updated_skills),
                "removed_skills": list(item.removed_skills),
                "skipped_manual_skills": list(item.skipped_manual_skills),
                "active_managed_skills": list(item.active_managed_skills),
            }
            for item in result.scouts
        ],
    }
