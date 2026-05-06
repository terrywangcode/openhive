"""Project-scoped connector installation and target binding store."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from re import search
from typing import cast
from uuid import uuid4

from packages.shared.api_types import JsonMap
from pydantic import BaseModel, ConfigDict, Field, field_validator

from hive.connectors.models import ConnectorTargetBinding
from hive.connectors.registry import ConnectorRegistry, ConnectorRegistryError
from hive.db.scoped import ScopedDB

_SENSITIVE_KEY_FRAGMENTS = ("secret", "token", "password", "api_key", "apikey", "credential")
_RAW_SECRET_MARKERS = (
    "sk-",
    "sk_live",
    "xoxb-",
    "secret=",
    "token=",
    "api_key=",
    "BEGIN PRIVATE KEY",
)
_ALLOWED_CREDENTIAL_HANDLE_PREFIXES = (
    "credential-handle://",
    "vault://",
    "gateway-credential://",
)


@dataclass(frozen=True)
class CredentialHandleInfo:
    """Safe public metadata derived from an opaque credential handle."""

    attached: bool
    fingerprint: str | None
    label: str | None


class ConnectorInstallationStoreError(Exception):
    """Raised when connector installation data cannot be recorded safely."""


def validate_credential_handle(value: str | None) -> CredentialHandleInfo | None:
    """Validate an opaque credential handle and return safe public metadata."""
    if value is None:
        return None
    handle = value.strip()
    if not handle:
        return None
    if handle != value or any(char.isspace() for char in value):
        raise ConnectorInstallationStoreError("credential_ref must be an opaque handle without whitespace.")
    if any(marker.casefold() in value.casefold() for marker in _RAW_SECRET_MARKERS):
        raise ConnectorInstallationStoreError("credential_ref must not contain raw secret material.")
    if not value.startswith(_ALLOWED_CREDENTIAL_HANDLE_PREFIXES):
        if len(value) > 40 and search(r"[A-Za-z0-9+/=_-]{32,}", value):
            raise ConnectorInstallationStoreError("credential_ref looks like raw secret material.")
        raise ConnectorInstallationStoreError("credential_ref must use an approved opaque handle scheme.")
    fingerprint = sha256(value.encode("utf-8")).hexdigest()[:12]
    label = value.rstrip("/").rsplit("/", 1)[-1] or value.split("://", 1)[0]
    return CredentialHandleInfo(attached=True, fingerprint=fingerprint, label=label[:64])


def resolve_credential_handle_for_connector(
    value: str | None,
    *,
    requires_credentials: bool,
) -> str | None:
    """Return a connector-safe credential handle or fail closed for unsafe values."""
    credential = validate_credential_handle(value)
    if credential is None or not credential.attached:
        if requires_credentials:
            raise ConnectorInstallationStoreError("Connector target binding requires an opaque credential handle.")
        return None
    return value


class ConnectorInstallationCreate(BaseModel):
    """Typed request for installing a connector within one project."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    connector_id: str = Field(min_length=1, max_length=128)
    version: str = Field(default="builtin", min_length=1, max_length=64)
    status: str = Field(default="enabled", min_length=1, max_length=32)
    installed_by: str | None = Field(default=None, max_length=128)
    installed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    config: JsonMap = Field(default_factory=dict)


class ConnectorTargetBindingCreate(BaseModel):
    """Typed request for a project-scoped connector target binding."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    binding_id: str | None = Field(default=None, min_length=1, max_length=64)
    connector_id: str = Field(min_length=1, max_length=128)
    capability_id: str = Field(min_length=1, max_length=128)
    target_type: str = Field(min_length=1, max_length=64)
    target_ref: JsonMap = Field(default_factory=dict)
    display_name: str = Field(min_length=1, max_length=128)
    allowed_actions: list[str] = Field(default_factory=list)
    credential_ref: str | None = Field(default=None, max_length=160)
    approval_policy: JsonMap = Field(default_factory=dict)
    enabled: bool = True

    @field_validator("allowed_actions")
    @classmethod
    def _validate_allowed_actions(cls, value: list[str]) -> list[str]:
        if any(not action.strip() for action in value):
            raise ValueError("allowed_actions entries must be non-empty strings")
        return value


class ConnectorTargetBindingUpdate(BaseModel):
    """Typed partial update for one project-scoped connector target binding."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    target_ref: JsonMap | None = None
    display_name: str | None = Field(default=None, min_length=1, max_length=128)
    allowed_actions: list[str] | None = None
    credential_ref: str | None = Field(default=None, max_length=160)
    approval_policy: JsonMap | None = None
    enabled: bool | None = None

    @field_validator("allowed_actions")
    @classmethod
    def _validate_allowed_actions(cls, value: list[str] | None) -> list[str] | None:
        if value is not None and any(not action.strip() for action in value):
            raise ValueError("allowed_actions entries must be non-empty strings")
        return value


class ConnectorInstallationStore:
    """Persist connector installations and target bindings through ScopedDB."""

    def __init__(self, db: ScopedDB, registry: ConnectorRegistry) -> None:
        self.db = db
        self.registry = registry

    async def install_connector(self, request: ConnectorInstallationCreate) -> dict[str, object]:
        """Create or update the project installation for a registered connector."""
        descriptor = self._descriptor(request.connector_id)
        _assert_no_secret_keys(request.config, path="config")
        rows = await self.db.query("connector_installations", connector_id=descriptor.connector_id)
        data = {
            "connector_id": descriptor.connector_id,
            "version": request.version,
            "status": request.status,
            "installed_by": request.installed_by,
            "installed_at": _naive_datetime(request.installed_at),
            "config": request.config,
            "updated_at": _now_naive(),
        }
        if rows:
            installation_id = _required_str(rows[0].get("id"), "installation id")
            await self.db.update_one("connector_installations", installation_id, **data)
            updated = await self.db.get_by_id("connector_installations", installation_id)
            if updated is None:
                raise ConnectorInstallationStoreError("Connector installation update lost scoped row.")
            return updated
        return await self.db.insert(
            "connector_installations",
            id=f"conn_inst_{uuid4().hex[:24]}",
            **data,
        )

    async def list_installations(self, *, status: str | None = None) -> list[dict[str, object]]:
        """List connector installations in project scope for admin/API use."""
        filters: dict[str, object] = {}
        if status is not None:
            filters["status"] = status
        rows = await self.db.query("connector_installations", **filters)
        return sorted(rows, key=_created_sort_key)

    async def create_target_binding(self, request: ConnectorTargetBindingCreate) -> ConnectorTargetBinding:
        """Create a target binding after validating connector and capability ownership."""
        descriptor = self._descriptor(request.connector_id)
        if descriptor.connector_type not in {"action", "publish"}:
            raise ConnectorInstallationStoreError(
                f"Connector {request.connector_id!r} does not support target bindings."
            )
        if request.capability_id not in descriptor.capabilities:
            raise ConnectorInstallationStoreError(
                f"Connector {request.connector_id!r} does not declare capability {request.capability_id!r}."
            )
        _assert_no_secret_keys(request.target_ref, path="target_ref")
        _assert_no_secret_keys(request.approval_policy, path="approval_policy")
        validate_credential_handle(request.credential_ref)
        binding_id = request.binding_id or f"conn_bind_{uuid4().hex[:24]}"
        existing = await self.db.get_by_id("connector_target_bindings", binding_id)
        if existing is not None:
            raise ConnectorInstallationStoreError(f"Connector target binding {binding_id!r} already exists.")
        row = await self.db.insert(
            "connector_target_bindings",
            id=binding_id,
            connector_id=descriptor.connector_id,
            capability_id=request.capability_id,
            target_type=request.target_type,
            target_ref=request.target_ref,
            display_name=request.display_name,
            allowed_actions=list(request.allowed_actions),
            credential_ref=request.credential_ref,
            approval_policy=request.approval_policy,
            enabled=request.enabled,
        )
        return _binding_from_row(row)

    async def list_target_bindings(
        self,
        *,
        connector_id: str | None = None,
        capability_id: str | None = None,
        enabled: bool | None = None,
    ) -> list[ConnectorTargetBinding]:
        """List target bindings in project scope, optionally filtered for admin/API use."""
        filters: dict[str, object] = {}
        if connector_id is not None:
            filters["connector_id"] = connector_id
        if capability_id is not None:
            filters["capability_id"] = capability_id
        if enabled is not None:
            filters["enabled"] = enabled
        rows = await self.db.query("connector_target_bindings", **filters)
        return [_binding_from_row(row) for row in sorted(rows, key=_created_sort_key)]

    async def get_target_binding(self, binding_id: str) -> ConnectorTargetBinding | None:
        """Fetch one project-scoped target binding as the execution connector contract."""
        row = await self.db.get_by_id("connector_target_bindings", binding_id)
        if row is None:
            return None
        return _binding_from_row(row)

    async def update_target_binding(
        self,
        binding_id: str,
        request: ConnectorTargetBindingUpdate,
    ) -> ConnectorTargetBinding | None:
        """Patch one project-scoped target binding without allowing connector/capability swaps."""
        existing = await self.db.get_by_id("connector_target_bindings", binding_id)
        if existing is None:
            return None
        connector_id = _required_str(existing.get("connector_id"), "connector id")
        self._descriptor(connector_id)
        data: dict[str, object] = {"updated_at": _now_naive()}
        if request.target_ref is not None:
            _assert_no_secret_keys(request.target_ref, path="target_ref")
            data["target_ref"] = request.target_ref
        if request.display_name is not None:
            data["display_name"] = request.display_name
        if request.allowed_actions is not None:
            data["allowed_actions"] = list(request.allowed_actions)
        if request.credential_ref is not None:
            validate_credential_handle(request.credential_ref)
            data["credential_ref"] = request.credential_ref
        if request.approval_policy is not None:
            _assert_no_secret_keys(request.approval_policy, path="approval_policy")
            data["approval_policy"] = request.approval_policy
        if request.enabled is not None:
            data["enabled"] = request.enabled
        await self.db.update_one("connector_target_bindings", binding_id, **data)
        updated = await self.db.get_by_id("connector_target_bindings", binding_id)
        if updated is None:
            raise ConnectorInstallationStoreError("Connector target binding update lost scoped row.")
        return _binding_from_row(updated)

    def _descriptor(self, connector_id: str):
        try:
            return self.registry.get_descriptor(connector_id)
        except ConnectorRegistryError as exc:
            raise ConnectorInstallationStoreError(str(exc)) from exc


def _binding_from_row(row: dict[str, object]) -> ConnectorTargetBinding:
    project_id = _required_str(row.get("project_id"), "project id")
    return ConnectorTargetBinding(
        binding_id=_required_str(row.get("id"), "binding id"),
        project_id=project_id,
        connector_id=_required_str(row.get("connector_id"), "connector id"),
        capability_id=_required_str(row.get("capability_id"), "capability id"),
        target_type=_required_str(row.get("target_type"), "target type"),
        target_ref=cast(JsonMap, row.get("target_ref") or {}),
        display_name=_required_str(row.get("display_name"), "display name"),
        allowed_actions=list(cast(list[str], row.get("allowed_actions") or [])),
        approval_policy_ref=_approval_policy_ref(row.get("approval_policy")),
        credential_ref=cast(str | None, row.get("credential_ref")),
        enabled=bool(row.get("enabled")),
    )


def _approval_policy_ref(value: object) -> str | None:
    if not isinstance(value, dict):
        return None
    policy_ref = value.get("policy_ref")
    return policy_ref if isinstance(policy_ref, str) else None


def _assert_no_secret_keys(value: object, *, path: str) -> None:
    if isinstance(value, dict):
        for key, nested in value.items():
            key_text = str(key).lower()
            if any(fragment in key_text for fragment in _SENSITIVE_KEY_FRAGMENTS):
                raise ConnectorInstallationStoreError(
                    f"{path}.{key} must use credential_ref handles instead of raw secret fields."
                )
            _assert_no_secret_keys(nested, path=f"{path}.{key}")
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _assert_no_secret_keys(nested, path=f"{path}[{index}]")


def _required_str(value: object, label: str) -> str:
    if isinstance(value, str) and value:
        return value
    raise ConnectorInstallationStoreError(f"{label} must be a non-empty string")


def _naive_datetime(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value
    return value.astimezone(UTC).replace(tzinfo=None)


def _now_naive() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _created_sort_key(row: dict[str, object]) -> object:
    return row.get("created_at") or ""
