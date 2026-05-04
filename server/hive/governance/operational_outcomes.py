"""Outcome tracking for governed operational actions."""

from __future__ import annotations

from datetime import UTC, datetime

from packages.shared.api_types import JsonMap
from pydantic import BaseModel, ConfigDict, Field

from hive.connectors.models import ConnectorOutcomeSyncRequest, OutcomeSyncConnector
from hive.db.scoped import ScopedDB
from hive.governance.operational_actions import OperationalActionSchemaError


class OperationalOutcomeError(Exception):
    """Raised when an operational outcome cannot be recorded safely."""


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
            fallback_status = str(existing.get("status")) if existing and existing.get("status") else "unknown"
            fallback_summary = (
                str(existing.get("summary")) if existing and existing.get("summary") else "Outcome sync failed."
            )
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
                    sync_error=str(exc),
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
