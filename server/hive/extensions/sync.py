"""Marketplace source sync models and preview snapshot client."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Protocol

import httpx
from pydantic import BaseModel, ConfigDict, Field

from hive.extensions.catalog import MarketplaceSourceRecord
from hive.extensions.loader import ManifestFilename
from hive.extensions.models import ExtensionManifestModel

_SNAPSHOT_PATH = "/catalog.manifests.json"


class MarketplaceSourceSyncClientError(Exception):
    """Raised when a remote marketplace source cannot be fetched or parsed."""


class SyncedCatalogEntry(BaseModel):
    """One extension payload imported from a synced source."""

    model_config = ConfigDict(frozen=True)

    manifest: ExtensionManifestModel
    manifest_filename: ManifestFilename = "extension.json"
    readme: str | None = None
    relative_dir: str | None = Field(default=None, min_length=1, max_length=160)

    @property
    def extension_id(self) -> str:
        extension = self.manifest.extension if hasattr(self.manifest, "extension") else self.manifest
        return extension.extension_id

    @property
    def version(self) -> str:
        extension = self.manifest.extension if hasattr(self.manifest, "extension") else self.manifest
        return extension.version


class MarketplaceSourceImportPayload(BaseModel):
    """Catalog entries fetched from one source sync client."""

    model_config = ConfigDict(frozen=True)

    items: tuple[SyncedCatalogEntry, ...] = Field(default_factory=tuple)
    fetched_at: datetime


class MarketplaceSourceSyncResult(BaseModel):
    """Serializable result returned after syncing one marketplace source."""

    model_config = ConfigDict(frozen=True)

    source_id: str
    accepted: bool
    status: str
    imported_count: int = 0
    synced_at: datetime | None = None


class MarketplaceSourceSyncClient(Protocol):
    """Contract for fetching syncable catalog payloads from a source."""

    def fetch_catalog(self, source: MarketplaceSourceRecord) -> MarketplaceSourceImportPayload:
        """Fetch and validate a source payload ready to import locally."""


class RemoteManifestSnapshotSyncClient:
    """Fetch a preview-era manifest snapshot from a remote source."""

    def __init__(self, *, timeout_seconds: float = 10.0) -> None:
        self._timeout_seconds = timeout_seconds

    def fetch_catalog(self, source: MarketplaceSourceRecord) -> MarketplaceSourceImportPayload:
        if not source.base_url:
            raise MarketplaceSourceSyncClientError(
                f"Marketplace source {source.source_id!r} does not define a base URL for sync."
            )

        url = source.base_url.rstrip("/") + _SNAPSHOT_PATH
        try:
            with httpx.Client(timeout=self._timeout_seconds, follow_redirects=True) as client:
                response = client.get(url)
                response.raise_for_status()
        except httpx.HTTPError as exc:
            raise MarketplaceSourceSyncClientError(
                f"Failed to fetch marketplace snapshot for source {source.source_id!r} from {url!r}: {exc}"
            ) from exc

        try:
            payload = _RemoteManifestSnapshot.model_validate(response.json())
        except Exception as exc:
            raise MarketplaceSourceSyncClientError(
                f"Marketplace snapshot for source {source.source_id!r} is invalid: {exc}"
            ) from exc

        return MarketplaceSourceImportPayload(
            items=payload.extensions,
            fetched_at=datetime.now(UTC).replace(tzinfo=None, microsecond=0),
        )


class _RemoteManifestSnapshot(BaseModel):
    """Preview sync payload used before the public community contract lands."""

    model_config = ConfigDict(frozen=True)

    extensions: tuple[SyncedCatalogEntry, ...] = Field(default_factory=tuple)
