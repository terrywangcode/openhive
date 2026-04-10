"""Local marketplace API endpoints for the Extension Hub."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from packages.shared.api_types import (
    ExtensionCatalogRecord,
    InstalledExtensionRecord,
    InstallExtensionRequest,
    InstallExtensionResponse,
    ListExtensionCatalogResponse,
    ListInstalledExtensionsResponse,
    SetExtensionEnabledRequest,
    SetExtensionEnabledResponse,
)

from hive.extensions.hub import (
    CatalogEntryNotFoundError,
    ExtensionCatalogQuery,
    ExtensionEnablementNotAllowedError,
    InstalledExtensionNotFoundError,
    LocalExtensionMarketplaceService,
)
from hive.extensions.models import TrustTier

router = APIRouter(prefix="/api/extensions", tags=["extensions"], redirect_slashes=False)


async def get_current_user() -> dict:
    """Get current authenticated user from session."""
    raise NotImplementedError("Must be overridden by main.py")


def get_extension_marketplace_service() -> LocalExtensionMarketplaceService:
    """Get the local extension marketplace service."""
    raise NotImplementedError("Must be overridden by main.py")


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
    _current_user: dict = Depends(get_current_user),
    service: LocalExtensionMarketplaceService = Depends(get_extension_marketplace_service),
) -> ListExtensionCatalogResponse:
    items = service.list_catalog_entries(
        ExtensionCatalogQuery(
            extension_type=extension_type,
            source_type=source_type,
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
    _current_user: dict = Depends(get_current_user),
    service: LocalExtensionMarketplaceService = Depends(get_extension_marketplace_service),
) -> ListInstalledExtensionsResponse:
    items = [
        InstalledExtensionRecord.model_validate(item.model_dump(mode="json"))
        for item in service.list_installed_extensions()
    ]
    return ListInstalledExtensionsResponse(items=items)


@router.post("/install", response_model=InstallExtensionResponse)
async def install_extension(
    request: InstallExtensionRequest,
    current_user: dict = Depends(get_current_user),
    service: LocalExtensionMarketplaceService = Depends(get_extension_marketplace_service),
) -> InstallExtensionResponse:
    try:
        record = service.install_extension(
            source_id=request.source_id,
            extension_id=request.extension_id,
            version=request.version,
            installed_by=current_user["user_id"],
        )
    except CatalogEntryNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return InstallExtensionResponse(
        extension_id=record.extension_id,
        version=record.version,
        install_state=record.install_state,
    )


@router.post("/{extension_id}/enable", response_model=SetExtensionEnabledResponse)
async def set_extension_enabled(
    extension_id: str,
    request: SetExtensionEnabledRequest,
    _current_user: dict = Depends(get_current_user),
    service: LocalExtensionMarketplaceService = Depends(get_extension_marketplace_service),
) -> SetExtensionEnabledResponse:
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
        raise HTTPException(status_code=409, detail=exc.decision.model_dump(mode="json")) from exc

    return SetExtensionEnabledResponse(
        extension_id=record.extension_id,
        version=record.version,
        install_state=record.install_state,
        enabled=record.enabled,
    )
