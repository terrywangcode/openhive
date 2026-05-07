"""Project-scoped operational pack installation lifecycle."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

from packages.shared.api_types import JsonMap
from pydantic import BaseModel, ConfigDict, Field, field_validator

from hive.db.scoped import ScopedDB
from hive.governance.operational_actions import DemoPackError, list_operational_pack_ids, load_operational_pack

_SENSITIVE_KEY_FRAGMENTS = ("secret", "token", "password", "api_key", "apikey", "credential")


class OperationalPackInstallationError(Exception):
    """Raised when project pack lifecycle state cannot be persisted safely."""


class OperationalPackInstallRequest(BaseModel):
    """Typed request to install or upsert one built-in operational pack for a project."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    pack_id: str = Field(min_length=1, max_length=128)
    version: str | None = Field(default=None, max_length=64)
    source: Literal["builtin", "project-local"] = "builtin"
    config: JsonMap = Field(default_factory=dict)
    installed_by: str | None = Field(default=None, max_length=128)
    installed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    enabled: bool = True

    @field_validator("pack_id")
    @classmethod
    def _clean_pack_id(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("pack_id must be non-empty")
        return stripped


class OperationalPackInstallationUpdate(BaseModel):
    """Typed partial update for one project operational pack installation."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    version: str | None = Field(default=None, max_length=64)
    config: JsonMap | None = None
    enabled: bool | None = None


class OperationalPackInstallationStore:
    """Persist operational pack install state through ScopedDB."""

    def __init__(self, db: ScopedDB) -> None:
        self.db = db

    async def install_pack(self, request: OperationalPackInstallRequest) -> dict[str, object]:
        """Install or update one catalog pack for this project."""
        pack = _load_known_pack(request.pack_id)
        _assert_no_secret_keys(request.config, path="config")
        rows = await self.db.query("operational_pack_installations", pack_id=pack.id)
        data = {
            "pack_id": pack.id,
            "version": request.version or pack.version,
            "source": request.source,
            "display_name": pack.display_name,
            "config": request.config,
            "installed_by": request.installed_by,
            "installed_at": _naive_datetime(request.installed_at),
            "enabled": request.enabled,
            "updated_at": _now_naive(),
            "deleted_at": None,
        }
        if rows:
            installation_id = _required_str(rows[0].get("id"), "installation id")
            await self.db.update_one("operational_pack_installations", installation_id, **data)
            updated = await self.db.get_by_id("operational_pack_installations", installation_id)
            if updated is None:
                raise OperationalPackInstallationError("Operational pack installation update lost scoped row.")
            return updated
        return await self.db.insert(
            "operational_pack_installations",
            id=f"op_pack_{uuid4().hex[:24]}",
            **data,
        )

    async def update_pack(
        self,
        pack_id: str,
        request: OperationalPackInstallationUpdate,
    ) -> dict[str, object] | None:
        """Patch one installed pack without changing pack identity or source."""
        _load_known_pack(pack_id)
        rows = await self.db.query("operational_pack_installations", pack_id=pack_id)
        if not rows:
            return None
        installation_id = _required_str(rows[0].get("id"), "installation id")
        data: dict[str, object] = {"updated_at": _now_naive()}
        if request.version is not None:
            data["version"] = request.version
        if request.config is not None:
            _assert_no_secret_keys(request.config, path="config")
            data["config"] = request.config
        if request.enabled is not None:
            data["enabled"] = request.enabled
        await self.db.update_one("operational_pack_installations", installation_id, **data)
        updated = await self.db.get_by_id("operational_pack_installations", installation_id)
        if updated is None:
            raise OperationalPackInstallationError("Operational pack installation update lost scoped row.")
        return updated

    async def list_installations(self, *, enabled: bool | None = None) -> list[dict[str, object]]:
        filters: dict[str, object] = {}
        if enabled is not None:
            filters["enabled"] = enabled
        rows = await self.db.query("operational_pack_installations", **filters)
        return sorted(rows, key=_created_sort_key)

    async def enabled_pack_ids(self) -> set[str]:
        rows = await self.list_installations(enabled=True)
        return {_required_str(row.get("pack_id"), "pack id") for row in rows}


def installed_pack_ids_from_rows(rows: list[Mapping[str, object]], *, enabled: bool | None = None) -> set[str]:
    result: set[str] = set()
    for row in rows:
        if enabled is not None and bool(row.get("enabled")) is not enabled:
            continue
        pack_id = row.get("pack_id")
        if isinstance(pack_id, str) and pack_id.strip():
            result.add(pack_id.strip())
    return result


def _load_known_pack(pack_id: str):
    if pack_id not in set(list_operational_pack_ids()):
        raise OperationalPackInstallationError(f"Unknown operational action pack {pack_id!r}.")
    try:
        return load_operational_pack(pack_id)
    except DemoPackError as exc:
        raise OperationalPackInstallationError(str(exc)) from exc


def _assert_no_secret_keys(value: Mapping[str, object], *, path: str) -> None:
    for key, nested in value.items():
        key_path = f"{path}.{key}"
        normalized = str(key).casefold()
        if any(fragment in normalized for fragment in _SENSITIVE_KEY_FRAGMENTS):
            raise OperationalPackInstallationError(
                f"Operational pack config must not store credential handles or secrets: {key_path}"
            )
        if isinstance(nested, Mapping):
            _assert_no_secret_keys(nested, path=key_path)


def _created_sort_key(row: Mapping[str, object]) -> datetime:
    value = row.get("created_at")
    if isinstance(value, datetime):
        return value
    return datetime.min


def _required_str(value: object, label: str) -> str:
    if isinstance(value, str) and value.strip():
        return value.strip()
    raise OperationalPackInstallationError(f"{label} must be a non-empty string")


def _naive_datetime(value: datetime) -> datetime:
    if value.tzinfo is not None:
        return value.astimezone(UTC).replace(tzinfo=None)
    return value


def _now_naive() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)
