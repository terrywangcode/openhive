"""Outcome tracking for governed operational actions."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from packages.shared.api_types import JsonMap
from pydantic import BaseModel, ConfigDict, Field

from hive.connectors.composition import build_default_connector_registry
from hive.connectors.installations import (
    ConnectorInstallationStore,
    ConnectorInstallationStoreError,
    resolve_credential_handle_for_connector,
)
from hive.connectors.models import ConnectorFactoryContext, ConnectorOutcomeSyncRequest, OutcomeSyncConnector
from hive.connectors.registry import ConnectorRegistry, ConnectorRegistryError
from hive.db.scoped import ScopedDB
from hive.governance.operational_actions import OperationalActionSchemaError
from hive.security.memory_sanitizer import MemorySanitizer

_SANITIZER = MemorySanitizer()


class OperationalOutcomeError(Exception):
    """Raised when an operational outcome cannot be recorded safely."""


@dataclass(frozen=True)
class OperationalOutcomeSyncItem:
    """Outcome sync result for one execution in a controlled runner pass."""

    execution_id: int
    status: str
    outcome_id: int | None = None
    reason: str | None = None
    error_detail: str | None = None


@dataclass(frozen=True)
class OperationalOutcomeSyncRunResult:
    """Aggregate outcome sync result for a project-scoped runner pass."""

    project_id: str
    scanned_count: int
    synced_count: int
    skipped_count: int
    failed_count: int
    items: tuple[OperationalOutcomeSyncItem, ...]


class OperationalOutcomeRecordRequest(BaseModel):
    """Typed request for recording a manual or connector-observed outcome."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    execution_id: int
    status: str = Field(min_length=1, max_length=32)
    summary: str | None = None
    observed_by: str | None = None
    observed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    source: str = Field(default="manual", min_length=1, max_length=64)
    external_ref: JsonMap | None = None
    sync_status: str = Field(default="not_synced", min_length=1, max_length=32)
    sync_error: str | None = None
    last_synced_at: datetime | None = None
    metadata: JsonMap = Field(default_factory=dict)


class OperationalOutcomeStore:
    """Persist outcome records through ScopedDB."""

    def __init__(self, db: ScopedDB) -> None:
        self.db = db

    async def record_execution_outcome(self, request: OperationalOutcomeRecordRequest) -> dict[str, object]:
        execution = await self.db.get_by_id("operational_action_executions", request.execution_id)
        if execution is None:
            raise OperationalOutcomeError("Execution not found in project scope.")
        proposal_id = _optional_int(execution.get("proposal_id"))
        connector_id = _optional_str(execution.get("connector_id"))
        change_id = _optional_int(execution.get("change_id"))
        outcome_key = f"execution:{request.execution_id}:latest"
        existing = await self.db.query("operational_action_outcomes", outcome_key=outcome_key)
        data = {
            "proposal_id": proposal_id,
            "execution_id": request.execution_id,
            "connector_id": connector_id,
            "outcome_key": outcome_key,
            "status": request.status,
            "summary": request.summary,
            "observed_by": request.observed_by,
            "observed_at": _naive_datetime(request.observed_at),
            "source": request.source,
            "external_ref": request.external_ref,
            "sync_status": request.sync_status,
            "sync_error": request.sync_error,
            "last_synced_at": _optional_naive_datetime(request.last_synced_at),
            "extra": request.metadata,
        }
        if existing:
            row_id = _required_int(existing[0].get("id"), "outcome id")
            await self.db.update_one("operational_action_outcomes", row_id, **data)
            updated = await self.db.get_by_id("operational_action_outcomes", row_id)
            if updated is None:
                raise OperationalOutcomeError("Outcome update did not return a scoped row.")
            row = updated
        else:
            row = await self.db.insert("operational_action_outcomes", **data)
        await self.db.insert(
            "operational_action_audit_events",
            proposal_id=proposal_id,
            execution_id=request.execution_id,
            change_id=change_id,
            event_type="outcome_recorded",
            actor_id=request.observed_by,
            message=f"Operational action outcome recorded as {request.status}.",
            extra={
                "outcome_id": _required_int(row.get("id"), "outcome id"),
                "outcome_key": outcome_key,
                "status": request.status,
                "source": request.source,
                "sync_status": request.sync_status,
            },
        )
        return row

    async def latest_for_execution(self, execution_id: int) -> dict[str, object] | None:
        rows = await self.db.query("operational_action_outcomes", outcome_key=f"execution:{execution_id}:latest")
        return rows[0] if rows else None

    async def sync_execution_outcome(
        self,
        *,
        execution_id: int,
        connector: OutcomeSyncConnector,
        target_binding_id: str | None = None,
        credential_handle: str | None = None,
    ) -> dict[str, object]:
        """Sync connector-observed status while preserving existing outcome state on failure."""
        execution = await self.db.get_by_id("operational_action_executions", execution_id)
        if execution is None:
            raise OperationalOutcomeError("Execution not found in project scope.")
        connector_id = _optional_str(execution.get("connector_id"))
        if connector_id != connector.connector_id:
            raise OperationalOutcomeError("Outcome sync connector does not match execution connector.")
        project_id = _required_str(execution.get("project_id"), "project id")
        proposal_id = _optional_int(execution.get("proposal_id"))
        existing = await self.latest_for_execution(execution_id)
        now = datetime.now(UTC)
        try:
            result = connector.sync_outcome(
                ConnectorOutcomeSyncRequest(
                    project_id=project_id,
                    execution_id=str(execution_id),
                    proposal_id=str(proposal_id) if proposal_id is not None else None,
                    connector_id=connector_id,
                    external_ref=_optional_json_map(execution.get("external_ref")),
                    target_binding_id=target_binding_id,
                    credential_handle=credential_handle,
                )
            )
        except Exception as exc:
            error_detail = _sanitize_sync_error(str(exc))
            fallback_status = str(existing.get("status")) if existing and existing.get("status") else "unknown"
            fallback_summary = (
                str(existing.get("summary")) if existing and existing.get("summary") else "Outcome sync failed."
            )
            if existing and existing.get("sync_status") == "succeeded":
                outcome_id = _required_int(existing.get("id"), "outcome id")
                await self.db.insert(
                    "operational_action_audit_events",
                    proposal_id=proposal_id,
                    execution_id=execution_id,
                    change_id=_optional_int(execution.get("change_id")),
                    event_type="outcome_sync_failed",
                    actor_id=None,
                    message="Operational action outcome sync failed; latest successful outcome preserved.",
                    extra={
                        "outcome_id": outcome_id,
                        "status": fallback_status,
                        "source": "connector_sync",
                        "sync_status": "failed",
                        "error_detail": error_detail,
                    },
                )
                return existing
            metadata = (
                dict(_optional_json_map(existing.get("extra") or existing.get("metadata")) or {})
                if existing
                else {}
            )
            metadata["last_sync_failure"] = {
                "connector_id": connector_id,
                "previous_outcome_id": existing.get("id") if existing else None,
            }
            return await self.record_execution_outcome(
                OperationalOutcomeRecordRequest(
                    execution_id=execution_id,
                    status=fallback_status,
                    summary=fallback_summary,
                    observed_by=None,
                    observed_at=now,
                    source="connector_sync",
                    external_ref=_optional_json_map(execution.get("external_ref")),
                    sync_status="failed",
                    sync_error=error_detail,
                    last_synced_at=now,
                    metadata=metadata,
                )
            )
        return await self.record_execution_outcome(
            OperationalOutcomeRecordRequest(
                execution_id=execution_id,
                status=result.status,
                summary=result.summary,
                observed_by=None,
                observed_at=result.observed_at,
                source="connector_sync",
                external_ref=result.external_ref or _optional_json_map(execution.get("external_ref")),
                sync_status="succeeded",
                sync_error=None,
                last_synced_at=result.observed_at,
                metadata=result.metadata,
            )
        )


class OperationalOutcomeSyncService:
    """Deterministically sync eligible connector-backed execution outcomes."""

    def __init__(
        self,
        *,
        project_id: str,
        workspace: Path,
        outcome_store: OperationalOutcomeStore,
        installation_store: ConnectorInstallationStore,
        connector_registry: ConnectorRegistry | None = None,
    ) -> None:
        self.project_id = project_id
        self.workspace = workspace
        self.outcome_store = outcome_store
        self.installation_store = installation_store
        self.connector_registry = connector_registry or build_default_connector_registry()

    async def sync_eligible_executions(
        self,
        *,
        statuses: Sequence[str] = ("succeeded",),
        limit: int = 100,
    ) -> OperationalOutcomeSyncRunResult:
        """Scan project-scoped executions and sync those with safe connector paths."""
        if limit <= 0:
            raise OperationalOutcomeError("Outcome sync limit must be positive.")
        executions = await self._candidate_executions(statuses=statuses, limit=limit)
        items = [await self.sync_execution(_required_int(row.get("id"), "execution id")) for row in executions]
        return OperationalOutcomeSyncRunResult(
            project_id=self.project_id,
            scanned_count=len(executions),
            synced_count=sum(1 for item in items if item.status == "synced"),
            skipped_count=sum(1 for item in items if item.status == "skipped"),
            failed_count=sum(1 for item in items if item.status == "failed"),
            items=tuple(items),
        )

    async def sync_execution(self, execution_id: int) -> OperationalOutcomeSyncItem:
        """Sync one execution or return a typed skip/failure reason."""
        execution = await self.outcome_store.db.get_by_id("operational_action_executions", execution_id)
        if execution is None:
            return OperationalOutcomeSyncItem(
                execution_id=execution_id,
                status="failed",
                error_detail="Execution not found in project scope.",
            )
        connector_id = _optional_str(execution.get("connector_id"))
        if not connector_id:
            return OperationalOutcomeSyncItem(
                execution_id=execution_id,
                status="skipped",
                reason="missing_connector_id",
            )
        try:
            descriptor = self.connector_registry.get_descriptor(connector_id)
        except ConnectorRegistryError as exc:
            return OperationalOutcomeSyncItem(
                execution_id=execution_id,
                status="failed",
                error_detail=_sanitize_sync_error(str(exc)),
            )
        if not descriptor.supports_status_sync:
            return OperationalOutcomeSyncItem(
                execution_id=execution_id,
                status="skipped",
                reason="connector_does_not_support_status_sync",
            )
        target_binding_id = execution_target_binding_id(execution)
        if target_binding_id is None:
            return OperationalOutcomeSyncItem(
                execution_id=execution_id,
                status="skipped",
                reason="missing_target_binding_id",
            )
        target_binding = await self.installation_store.get_target_binding(target_binding_id)
        if target_binding is None or not target_binding.enabled:
            return OperationalOutcomeSyncItem(
                execution_id=execution_id,
                status="skipped",
                reason="target_binding_not_enabled",
            )
        if target_binding.connector_id != connector_id:
            return OperationalOutcomeSyncItem(
                execution_id=execution_id,
                status="failed",
                error_detail="Connector target binding does not match execution connector.",
            )
        try:
            credential_handle = resolve_credential_handle_for_connector(
                target_binding.credential_ref,
                requires_credentials=bool(descriptor.credential_classes),
            )
        except ConnectorInstallationStoreError as exc:
            return OperationalOutcomeSyncItem(
                execution_id=execution_id,
                status="failed",
                error_detail=_sanitize_sync_error(str(exc)),
            )
        try:
            connector = self.connector_registry.create_action_connector(
                connector_id,
                ConnectorFactoryContext(
                    project_id=self.project_id,
                    workspace=self.workspace,
                    target_binding=target_binding,
                ),
            )
        except ConnectorRegistryError as exc:
            return OperationalOutcomeSyncItem(
                execution_id=execution_id,
                status="failed",
                error_detail=_sanitize_sync_error(str(exc)),
            )
        if not callable(getattr(connector, "sync_outcome", None)):
            return OperationalOutcomeSyncItem(
                execution_id=execution_id,
                status="skipped",
                reason="connector_has_no_outcome_sync_hook",
            )
        try:
            row = await self.outcome_store.sync_execution_outcome(
                execution_id=execution_id,
                connector=connector,
                target_binding_id=target_binding.binding_id,
                credential_handle=credential_handle,
            )
        except OperationalOutcomeError as exc:
            return OperationalOutcomeSyncItem(
                execution_id=execution_id,
                status="failed",
                error_detail=_sanitize_sync_error(str(exc)),
            )
        if row.get("sync_status") == "failed":
            return OperationalOutcomeSyncItem(
                execution_id=execution_id,
                status="failed",
                outcome_id=_optional_int(row.get("id")),
                error_detail=_optional_str(row.get("sync_error")),
            )
        return OperationalOutcomeSyncItem(
            execution_id=execution_id,
            status="synced",
            outcome_id=_optional_int(row.get("id")),
        )

    async def _candidate_executions(self, *, statuses: Sequence[str], limit: int) -> list[Mapping[str, object]]:
        rows_by_id: dict[int, Mapping[str, object]] = {}
        if statuses:
            for status in statuses:
                rows = await self.outcome_store.db.query("operational_action_executions", status=status)
                for row in rows:
                    rows_by_id[_required_int(row.get("id"), "execution id")] = row
        else:
            rows = await self.outcome_store.db.query("operational_action_executions")
            for row in rows:
                rows_by_id[_required_int(row.get("id"), "execution id")] = row
        return sorted(rows_by_id.values(), key=_execution_sort_key)[:limit]


def execution_target_binding_id(row: Mapping[str, object]) -> str | None:
    """Extract a persisted target binding id from execution result or dry-run metadata."""
    result = row.get("result")
    if isinstance(result, Mapping):
        target_binding_id = result.get("target_binding_id")
        if isinstance(target_binding_id, str) and target_binding_id.strip():
            return target_binding_id.strip()

    dry_run_result = row.get("dry_run_result")
    if isinstance(dry_run_result, Mapping):
        preview = dry_run_result.get("redacted_payload_preview")
        if isinstance(preview, Mapping):
            target_binding_id = preview.get("target_binding_id")
            if isinstance(target_binding_id, str) and target_binding_id.strip():
                return target_binding_id.strip()
    return None


def _execution_sort_key(row: Mapping[str, object]) -> tuple[object, object]:
    completed_at = row.get("completed_at")
    created_at = row.get("created_at")
    return (completed_at or created_at or "", _optional_int(row.get("id")) or 0)


def _required_int(value: object, label: str) -> int:
    if isinstance(value, bool):
        raise OperationalActionSchemaError(f"{label} must be an integer")
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    raise OperationalActionSchemaError(f"{label} must be an integer")


def _optional_int(value: object) -> int | None:
    if value is None:
        return None
    return _required_int(value, "integer value")


def _optional_str(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return str(value)


def _required_str(value: object, label: str) -> str:
    if isinstance(value, str) and value:
        return value
    raise OperationalActionSchemaError(f"{label} must be a non-empty string")


def _optional_json_map(value: object) -> JsonMap | None:
    if isinstance(value, dict):
        return value
    return None


def _naive_datetime(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value
    return value.astimezone(UTC).replace(tzinfo=None)


def _optional_naive_datetime(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return _naive_datetime(value)


def _sanitize_sync_error(value: str) -> str:
    sanitized = _SANITIZER.sanitize(value)
    return sanitized if sanitized.strip() else "Outcome sync failed."
