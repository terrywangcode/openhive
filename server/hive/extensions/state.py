"""File-backed extension marketplace state for the local marketplace."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from threading import Lock

from pydantic import BaseModel, ConfigDict, Field

from hive.extensions.catalog import (
    InstalledExtensionRecord,
    LocalExtensionCatalogService,
    MarketplaceSourceRecord,
)


class InstalledExtensionStateStore:
    """Persist installed extension state in a small JSON file."""

    def __init__(self, state_path: Path) -> None:
        self._state_path = state_path
        self._lock = Lock()

    def list_records(self) -> tuple[InstalledExtensionRecord, ...]:
        with self._lock:
            records = self._read_records_unlocked()
        return LocalExtensionCatalogService.list_installed_extensions(list(records))

    def get_record(self, extension_id: str) -> InstalledExtensionRecord | None:
        with self._lock:
            for record in self._read_records_unlocked():
                if record.extension_id == extension_id:
                    return record
        return None

    def save_record(self, record: InstalledExtensionRecord) -> InstalledExtensionRecord:
        with self._lock:
            records = {item.extension_id: item for item in self._read_records_unlocked()}
            records[record.extension_id] = record
            self._write_records_unlocked(tuple(records.values()))
        return record

    def _read_records_unlocked(self) -> tuple[InstalledExtensionRecord, ...]:
        if not self._state_path.exists():
            return ()

        try:
            payload = json.loads(self._state_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"Installed extension state file {self._state_path} is not valid JSON.") from exc

        if not isinstance(payload, list):
            raise RuntimeError(f"Installed extension state file {self._state_path} must contain a JSON array.")

        return tuple(InstalledExtensionRecord.model_validate(item) for item in payload)

    def _write_records_unlocked(self, records: tuple[InstalledExtensionRecord, ...]) -> None:
        self._state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self._state_path.with_suffix(self._state_path.suffix + ".tmp")
        payload = [record.model_dump(mode="json") for record in records]
        tmp_path.write_text(json.dumps(payload, ensure_ascii=True, indent=2), encoding="utf-8")
        tmp_path.replace(self._state_path)


class MarketplaceSourceStateRecord(BaseModel):
    """Persisted sync metadata for one configured marketplace source."""

    model_config = ConfigDict(frozen=True)

    source_id: str = Field(min_length=1, max_length=120)
    last_sync_at: datetime | None = None
    last_sync_status: str | None = None


class MarketplaceSourceStateStore:
    """Persist sync timestamps and statuses for configured sources."""

    def __init__(self, state_path: Path) -> None:
        self._state_path = state_path
        self._lock = Lock()

    def list_records(
        self,
        configured_sources: list[MarketplaceSourceRecord],
    ) -> tuple[MarketplaceSourceRecord, ...]:
        with self._lock:
            persisted = {item.source_id: item for item in self._read_records_unlocked()}
        return tuple(
            source.model_copy(
                update=persisted.get(
                    source.source_id, MarketplaceSourceStateRecord(source_id=source.source_id)
                ).model_dump()
            )
            for source in configured_sources
        )

    def save_sync_state(
        self,
        *,
        source_id: str,
        synced_at: datetime | None,
        status: str | None,
    ) -> MarketplaceSourceStateRecord:
        record = MarketplaceSourceStateRecord(
            source_id=source_id,
            last_sync_at=synced_at,
            last_sync_status=status,
        )
        with self._lock:
            records = {item.source_id: item for item in self._read_records_unlocked()}
            records[source_id] = record
            self._write_records_unlocked(tuple(records.values()))
        return record

    def _read_records_unlocked(self) -> tuple[MarketplaceSourceStateRecord, ...]:
        if not self._state_path.exists():
            return ()

        try:
            payload = json.loads(self._state_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"Marketplace source state file {self._state_path} is not valid JSON.") from exc

        if not isinstance(payload, list):
            raise RuntimeError(f"Marketplace source state file {self._state_path} must contain a JSON array.")

        return tuple(MarketplaceSourceStateRecord.model_validate(item) for item in payload)

    def _write_records_unlocked(self, records: tuple[MarketplaceSourceStateRecord, ...]) -> None:
        self._state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self._state_path.with_suffix(self._state_path.suffix + ".tmp")
        payload = [record.model_dump(mode="json") for record in sorted(records, key=lambda item: item.source_id)]
        tmp_path.write_text(json.dumps(payload, ensure_ascii=True, indent=2), encoding="utf-8")
        tmp_path.replace(self._state_path)
