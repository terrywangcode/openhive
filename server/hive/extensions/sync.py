"""Marketplace source sync models and remote catalog clients."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import PurePosixPath
from typing import Protocol

import httpx
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from hive.extensions.catalog import (
    ImportedCatalogMetadata,
    MarketplaceSourceRecord,
    MarketplaceSourceType,
)
from hive.extensions.loader import ManifestFilename
from hive.extensions.models import ExtensionManifestModel

_SNAPSHOT_PATH = "/catalog.manifests.json"
_COMMUNITY_CATALOG_LIST_PATH = "/api/catalog/extensions"


class MarketplaceSourceSyncClientError(Exception):
    """Raised when a remote marketplace source cannot be fetched or parsed."""


class SyncedCatalogEntry(BaseModel):
    """One extension payload imported from a synced source."""

    model_config = ConfigDict(frozen=True)

    manifest: ExtensionManifestModel
    manifest_filename: ManifestFilename = "extension.json"
    readme: str | None = None
    relative_dir: str | None = Field(default=None, min_length=1, max_length=160)
    catalog_metadata: ImportedCatalogMetadata | None = None

    @field_validator("relative_dir")
    @classmethod
    def _validate_relative_dir(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if "\\" in value:
            raise ValueError("relative_dir must use forward slashes.")

        path = PurePosixPath(value)
        if path.is_absolute():
            raise ValueError("relative_dir must be relative.")
        raw_parts = value.split("/")
        if any(part in {"", ".", ".."} for part in raw_parts):
            raise ValueError("relative_dir must not contain empty, current, or parent path segments.")
        return value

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


class CommunityCatalogExtensionRecord(BaseModel):
    """One published extension record exposed by the community marketplace."""

    model_config = ConfigDict(frozen=True)

    extension_id: str
    extension_type: str
    version: str
    publisher: str
    display_name: str
    description: str
    trust_tier: str
    review_status: str
    supported_channel_providers: tuple[str, ...] = Field(default_factory=tuple)
    capabilities_provided: tuple[str, ...] = Field(default_factory=tuple)
    capabilities_required: tuple[str, ...] = Field(default_factory=tuple)
    install_ref: str
    docs_url: str | None = None
    homepage_url: str | None = None


class CommunityCatalogListResponse(BaseModel):
    """List payload returned by the community marketplace contract."""

    model_config = ConfigDict(frozen=True)

    items: tuple[CommunityCatalogExtensionRecord, ...] = Field(default_factory=tuple)

    @model_validator(mode="before")
    @classmethod
    def _coerce_list_payload(cls, value: object) -> object:
        if isinstance(value, list):
            return {"items": value}
        return value


class CommunityMarketplaceSyncClient:
    """Consume the community marketplace catalog contract for local sync jobs."""

    def __init__(
        self,
        *,
        timeout_seconds: float = 10.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._timeout_seconds = timeout_seconds
        self._transport = transport

    def fetch_catalog(self, source: MarketplaceSourceRecord) -> MarketplaceSourceImportPayload:
        if not source.base_url:
            raise MarketplaceSourceSyncClientError(
                f"Marketplace source {source.source_id!r} does not define a base URL for sync."
            )

        list_url = source.base_url.rstrip("/") + _COMMUNITY_CATALOG_LIST_PATH
        records = self._fetch_catalog_records(list_url, source)
        items = tuple(self._fetch_synced_entry(source, record) for record in records)
        return MarketplaceSourceImportPayload(
            items=items,
            fetched_at=datetime.now(UTC).replace(tzinfo=None, microsecond=0),
        )

    def _fetch_catalog_records(
        self,
        list_url: str,
        source: MarketplaceSourceRecord,
    ) -> tuple[CommunityCatalogExtensionRecord, ...]:
        try:
            with httpx.Client(
                timeout=self._timeout_seconds,
                follow_redirects=True,
                transport=self._transport,
            ) as client:
                response = client.get(list_url)
                response.raise_for_status()
        except httpx.HTTPError as exc:
            raise MarketplaceSourceSyncClientError(
                f"Failed to fetch community catalog for source {source.source_id!r} from {list_url!r}: {exc}"
            ) from exc

        try:
            payload = CommunityCatalogListResponse.model_validate(response.json())
        except Exception as exc:
            raise MarketplaceSourceSyncClientError(
                f"Community catalog response for source {source.source_id!r} is invalid: {exc}"
            ) from exc
        return payload.items

    def _fetch_synced_entry(
        self,
        source: MarketplaceSourceRecord,
        record: CommunityCatalogExtensionRecord,
    ) -> SyncedCatalogEntry:
        install_url = _resolve_remote_ref(source.base_url or "", record.install_ref)
        manifest = self._fetch_manifest(install_url, source, record)
        patched_manifest = _apply_catalog_record_to_manifest(manifest, record)
        return SyncedCatalogEntry(
            manifest=patched_manifest,
            manifest_filename=_manifest_filename_for_ref(install_url),
            relative_dir=_relative_dir_for_record(record),
            catalog_metadata=ImportedCatalogMetadata(
                review_status=record.review_status,
                docs_url=_resolve_optional_remote_ref(source.base_url or "", record.docs_url),
            ),
        )

    def _fetch_manifest(
        self,
        install_url: str,
        source: MarketplaceSourceRecord,
        record: CommunityCatalogExtensionRecord,
    ) -> ExtensionManifestModel:
        try:
            with httpx.Client(
                timeout=self._timeout_seconds,
                follow_redirects=True,
                transport=self._transport,
            ) as client:
                response = client.get(install_url)
                response.raise_for_status()
        except httpx.HTTPError as exc:
            raise MarketplaceSourceSyncClientError(
                "Failed to fetch installable manifest for "
                f"{record.extension_id!r} from source {source.source_id!r}: {exc}"
            ) from exc

        try:
            return _parse_manifest_payload(
                install_url,
                response.text,
            )
        except Exception as exc:
            raise MarketplaceSourceSyncClientError(
                f"Install manifest for {record.extension_id!r} from source {source.source_id!r} is invalid: {exc}"
            ) from exc


class DefaultMarketplaceSyncClient:
    """Dispatch source syncs to the right remote contract adapter."""

    def __init__(
        self,
        *,
        community_client: CommunityMarketplaceSyncClient | None = None,
        fallback_client: RemoteManifestSnapshotSyncClient | None = None,
    ) -> None:
        self._community_client = community_client or CommunityMarketplaceSyncClient()
        self._fallback_client = fallback_client or RemoteManifestSnapshotSyncClient()

    def fetch_catalog(self, source: MarketplaceSourceRecord) -> MarketplaceSourceImportPayload:
        if source.source_type == MarketplaceSourceType.COMMUNITY_REGISTRY:
            return self._community_client.fetch_catalog(source)
        return self._fallback_client.fetch_catalog(source)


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


def _resolve_remote_ref(base_url: str, ref: str) -> str:
    if ref.startswith(("http://", "https://")):
        return ref
    if ref.startswith("/"):
        return base_url.rstrip("/") + ref
    return base_url.rstrip("/") + "/" + ref.lstrip("/")


def _resolve_optional_remote_ref(base_url: str, ref: str | None) -> str | None:
    if ref is None:
        return None
    return _resolve_remote_ref(base_url, ref)


def _manifest_filename_for_ref(ref: str) -> ManifestFilename:
    name = PurePosixPath(ref).name
    if name.endswith(".yaml"):
        return "extension.yaml"
    if name.endswith(".yml"):
        return "extension.yml"
    return "extension.json"


def _relative_dir_for_record(record: CommunityCatalogExtensionRecord) -> str:
    slug = record.extension_id.replace("/", "-").replace(":", "-")
    return f"{slug}-{record.version}"


def _apply_catalog_record_to_manifest(
    manifest: ExtensionManifestModel,
    record: CommunityCatalogExtensionRecord,
) -> ExtensionManifestModel:
    extension = manifest.extension if hasattr(manifest, "extension") else manifest
    if extension.extension_id != record.extension_id:
        raise ValueError(
            f"Manifest extension_id {extension.extension_id!r} does not match catalog record {record.extension_id!r}."
        )
    if extension.extension_type.value != record.extension_type:
        raise ValueError(
            "Manifest extension_type "
            f"{extension.extension_type.value!r} does not match catalog "
            f"record {record.extension_type!r}."
        )
    if extension.version != record.version:
        raise ValueError(f"Manifest version {extension.version!r} does not match catalog record {record.version!r}.")

    updated_extension = extension.__class__.model_validate(
        {
            **extension.model_dump(mode="json"),
            "publisher": record.publisher,
            "display_name": record.display_name,
            "description": record.description,
            "trust_tier": record.trust_tier,
            "supported_channel_providers": list(record.supported_channel_providers),
            "capabilities_provided": list(record.capabilities_provided),
            "capabilities_required": list(record.capabilities_required),
        }
    )
    if hasattr(manifest, "extension"):
        return manifest.model_copy(update={"extension": updated_extension})
    return updated_extension


def _parse_manifest_payload(
    install_url: str,
    raw_text: str,
) -> ExtensionManifestModel:
    from json import loads as json_loads

    import yaml

    from hive.extensions.models import parse_extension_manifest

    if install_url.endswith(".yaml") or install_url.endswith(".yml"):
        payload = yaml.safe_load(raw_text)
    else:
        payload = json_loads(raw_text)
    if not isinstance(payload, dict):
        raise ValueError("manifest payload must be an object")
    return parse_extension_manifest(payload)
