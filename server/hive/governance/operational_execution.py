"""Connector-backed execution for approved operational actions."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, cast

from packages.shared.api_types import JsonMap

from hive.connectors.composition import build_default_connector_registry
from hive.connectors.installations import (
    ConnectorInstallationStoreError,
    resolve_credential_handle_for_connector,
)
from hive.connectors.local_record import (
    LOCAL_RECORD_CONNECTOR_ID,
    LocalRecordConnector,
    default_local_record_target_binding,
    render_business_action_record,
)
from hive.connectors.models import (
    BusinessActionConnector,
    BusinessActionDryRunResult,
    BusinessActionExecutionRequest,
    BusinessActionExecutionResult,
    ConnectorFactoryContext,
    ConnectorTargetBinding,
)
from hive.connectors.registry import ConnectorRegistry, ConnectorRegistryError
from hive.governance.operational_actions import (
    OperationalActionMetadata,
    OperationalActionSchemaError,
    validate_operational_action_metadata,
)
from hive.governance.operational_store import OperationalActionStore
from hive.security.memory_sanitizer import MemorySanitizer

_SANITIZER = MemorySanitizer()

__all__ = [
    "BusinessActionConnector",
    "BusinessActionDryRunResult",
    "BusinessActionExecutionRequest",
    "BusinessActionExecutionResult",
    "LocalRecordConnector",
    "OperationalActionExecutionService",
    "OperationalExecutionError",
    "OperationalExecutionOutcome",
    "compute_business_action_idempotency_key",
    "render_business_action_record",
]


class OperationalExecutionError(Exception):
    """Raised when an approved operational action cannot execute safely."""


@dataclass(frozen=True)
class OperationalExecutionOutcome:
    """Governance-facing result for an approved operational action execution."""

    status: Literal["applied", "failed"]
    affected_paths: tuple[str, ...]
    commit_hash: str | None
    details: dict[str, object]
    error_detail: str | None = None


class OperationalActionExecutionService:
    """Execute approved operational actions with idempotency and audit records."""

    def __init__(
        self,
        *,
        project_id: str,
        workspace: Path,
        store: OperationalActionStore,
        connector: BusinessActionConnector | None = None,
        connector_registry: ConnectorRegistry | None = None,
        target_binding: ConnectorTargetBinding | None = None,
        connector_id: str | None = None,
    ) -> None:
        self.project_id = project_id
        self.workspace = workspace
        self.store = store
        self.connector = connector
        self.connector_registry = connector_registry or build_default_connector_registry()
        self.target_binding = target_binding
        self.connector_id = connector_id

    async def execute_approved_change(
        self,
        *,
        change_id: int,
        description: str,
        metadata: Mapping[str, object],
        approved_by: str,
    ) -> OperationalExecutionOutcome:
        operational_action = validate_operational_action_metadata(metadata)
        materialized = await self.store.materialize_from_change(
            change_id=change_id,
            metadata=metadata,
            status="executing",
        )
        try:
            connector_id = self.connector.connector_id if self.connector is not None else self._resolve_connector_id(
                operational_action
            )
        except OperationalExecutionError as exc:
            connector_id = "unresolved"
            idempotency_key = compute_business_action_idempotency_key(
                project_id=self.project_id,
                change_id=change_id,
                connector_id=connector_id,
                metadata=operational_action,
                target_binding_id=None,
            )
            failed_execution = await self.store.create_execution(
                proposal_id=materialized.proposal_id,
                change_id=change_id,
                connector_id=connector_id,
                idempotency_key=idempotency_key,
                status="queued",
            )
            await self._mark_execution_failed(
                execution_id=_required_int(failed_execution.get("id"), "execution id"),
                proposal_id=materialized.proposal_id,
                change_id=change_id,
                approved_by=approved_by,
                error_detail=str(exc),
            )
            raise
        idempotency_key = compute_business_action_idempotency_key(
            project_id=self.project_id,
            change_id=change_id,
            connector_id=connector_id,
            metadata=operational_action,
            target_binding_id=self._idempotency_target_binding_id(connector_id),
        )
        existing_execution = await self.store.find_execution_by_idempotency_key(idempotency_key)
        if existing_execution and existing_execution.get("status") == "succeeded":
            affected_paths = _string_list(existing_execution.get("affected_paths"))
            await self.store.create_audit_event(
                proposal_id=materialized.proposal_id,
                execution_id=_required_int(existing_execution.get("id"), "execution id"),
                change_id=change_id,
                event_type="execution_retry_skipped",
                actor_id=approved_by,
                message="Duplicate approved execution skipped by idempotency key.",
                metadata={"idempotency_key": idempotency_key},
            )
            await self.store.update_proposal_status(
                materialized.proposal_id,
                status="applied",
                actor_id=approved_by,
                message=f"Operational action #{materialized.proposal_id} already executed.",
            )
            return OperationalExecutionOutcome(
                status="applied",
                affected_paths=tuple(affected_paths),
                commit_hash=None,
                details={
                    "change_type": "business_action",
                    "connector_id": connector_id,
                    "execution_id": _required_int(existing_execution.get("id"), "execution id"),
                    "idempotency_key": idempotency_key,
                    "idempotent_replay": True,
                },
            )

        try:
            connector = self._resolve_connector(operational_action)
            target_binding = self._resolve_target_binding(connector.connector_id)
        except OperationalExecutionError as exc:
            failed_execution = existing_execution or await self.store.create_execution(
                proposal_id=materialized.proposal_id,
                change_id=change_id,
                connector_id=connector_id,
                idempotency_key=idempotency_key,
                status="queued",
            )
            await self._mark_execution_failed(
                execution_id=_required_int(failed_execution.get("id"), "execution id"),
                proposal_id=materialized.proposal_id,
                change_id=change_id,
                approved_by=approved_by,
                error_detail=str(exc),
            )
            raise

        execution = existing_execution or await self.store.create_execution(
            proposal_id=materialized.proposal_id,
            change_id=change_id,
            connector_id=connector.connector_id,
            idempotency_key=idempotency_key,
            status="queued",
        )
        execution_id = _required_int(execution.get("id"), "execution id")
        request = _build_execution_request(
            project_id=self.project_id,
            proposal_id=materialized.proposal_id,
            change_id=change_id,
            connector_id=connector.connector_id,
            metadata=operational_action,
            raw_metadata=metadata,
            description=description,
            approved_by=approved_by,
            idempotency_key=idempotency_key,
            target_binding=target_binding,
        )
        attempt_count = _attempt_count(execution) + 1
        try:
            dry_run = connector.dry_run(request)
            await self.store.update_execution(
                execution_id,
                status="queued",
                dry_run_result=dry_run.model_dump(mode="json"),
                attempt_count=attempt_count,
            )
            await self.store.update_execution(
                execution_id,
                status="running",
                attempt_count=attempt_count,
            )
            result = connector.execute(request)
        except Exception as exc:
            error_detail = _sanitize_error_detail(str(exc))
            await self._mark_execution_failed(
                execution_id=execution_id,
                proposal_id=materialized.proposal_id,
                change_id=change_id,
                approved_by=approved_by,
                error_detail=error_detail,
            )
            raise OperationalExecutionError(error_detail) from exc
        completed_at = datetime.now(UTC).replace(tzinfo=None)
        if result.status == "succeeded":
            await self.store.update_execution(
                execution_id,
                status="succeeded",
                result=result.redacted_result,
                external_ref=result.external_ref,
                affected_paths=result.affected_paths,
                completed_at=completed_at,
            )
            await self.store.update_proposal_status(
                materialized.proposal_id,
                status="applied",
                actor_id=approved_by,
                message=f"Operational action #{materialized.proposal_id} executed successfully.",
                metadata={"execution_id": execution_id, "idempotency_key": idempotency_key},
            )
            return OperationalExecutionOutcome(
                status="applied",
                affected_paths=tuple(result.affected_paths),
                commit_hash=result.commit_hash,
                details={
                    "change_type": "business_action",
                    "connector_id": connector.connector_id,
                    "target_binding_id": target_binding.binding_id if target_binding else None,
                    "execution_id": execution_id,
                    "idempotency_key": idempotency_key,
                    "summary": result.summary,
                },
            )

        result_error_detail = _sanitize_error_detail(result.error_detail) if result.error_detail else None
        await self.store.update_execution(
            execution_id,
            status=result.status,
            result=result.redacted_result,
            external_ref=result.external_ref,
            affected_paths=result.affected_paths,
            error_detail=result_error_detail,
            completed_at=completed_at,
        )
        await self.store.update_proposal_status(
            materialized.proposal_id,
            status="failed" if result.status == "failed" else "retryable",
            actor_id=approved_by,
            message=f"Operational action #{materialized.proposal_id} execution did not succeed.",
            metadata={"execution_id": execution_id, "error_detail": result_error_detail},
        )
        raise OperationalExecutionError(result_error_detail or _sanitize_error_detail(result.summary))

    def _resolve_connector(self, metadata: OperationalActionMetadata) -> BusinessActionConnector:
        if self.connector is not None:
            return self.connector

        connector_id = self._resolve_connector_id(metadata)
        try:
            self.connector_registry.get_descriptor(connector_id)
        except ConnectorRegistryError as exc:
            raise OperationalExecutionError(str(exc)) from exc
        target_binding = self._resolve_target_binding(connector_id)
        if target_binding is None:
            raise OperationalExecutionError(
                f"Connector {connector_id!r} requires an enabled project target binding."
            )
        try:
            return self.connector_registry.create_action_connector(
                connector_id,
                ConnectorFactoryContext(
                    project_id=self.project_id,
                    workspace=self.workspace,
                    target_binding=target_binding,
                ),
            )
        except ConnectorRegistryError as exc:
            raise OperationalExecutionError(str(exc)) from exc

    def _resolve_connector_id(self, metadata: OperationalActionMetadata) -> str:
        if self.connector_id:
            return self.connector_id
        if self.target_binding is not None:
            return self.target_binding.connector_id
        payload_connector_id = metadata.proposed_action.payload.get("connector_id")
        if isinstance(payload_connector_id, str) and payload_connector_id.strip():
            return payload_connector_id.strip()
        if metadata.proposed_action.payload.get("requires_target_binding") is True:
            raise OperationalExecutionError("Operational action requires an explicit connector target binding.")
        return LOCAL_RECORD_CONNECTOR_ID

    def _resolve_target_binding(self, connector_id: str) -> ConnectorTargetBinding | None:
        if self.target_binding is not None:
            if self.target_binding.project_id != self.project_id:
                raise OperationalExecutionError("Connector target binding project does not match execution project.")
            if self.target_binding.connector_id != connector_id:
                raise OperationalExecutionError("Connector target binding does not match requested connector.")
            if not self.target_binding.enabled:
                raise OperationalExecutionError("Connector target binding is disabled.")
            try:
                descriptor = self.connector_registry.get_descriptor(connector_id)
            except ConnectorRegistryError as exc:
                if self.connector is None:
                    raise OperationalExecutionError(str(exc)) from exc
            else:
                if self.target_binding.capability_id not in descriptor.capabilities:
                    raise OperationalExecutionError("Connector target binding capability is not compatible.")
                try:
                    resolve_credential_handle_for_connector(
                        self.target_binding.credential_ref,
                        requires_credentials=bool(descriptor.credential_classes),
                    )
                except ConnectorInstallationStoreError as exc:
                    raise OperationalExecutionError(str(exc)) from exc
            return self.target_binding
        if connector_id == LOCAL_RECORD_CONNECTOR_ID:
            return default_local_record_target_binding(self.project_id)
        return None

    def _idempotency_target_binding_id(self, connector_id: str) -> str | None:
        if self.target_binding is not None:
            return self.target_binding.binding_id
        if connector_id == LOCAL_RECORD_CONNECTOR_ID:
            return default_local_record_target_binding(self.project_id).binding_id
        return None

    async def _mark_execution_failed(
        self,
        *,
        execution_id: int,
        proposal_id: int,
        change_id: int,
        approved_by: str,
        error_detail: str,
    ) -> None:
        completed_at = datetime.now(UTC).replace(tzinfo=None)
        sanitized_error_detail = _sanitize_error_detail(error_detail)
        await self.store.update_execution(
            execution_id,
            status="failed",
            result={"exception": "connector_error"},
            error_detail=sanitized_error_detail,
            completed_at=completed_at,
        )
        await self.store.update_proposal_status(
            proposal_id,
            status="failed",
            actor_id=approved_by,
            message=f"Operational action #{proposal_id} execution failed before connector completion.",
            metadata={"execution_id": execution_id, "change_id": change_id, "error_detail": sanitized_error_detail},
        )


def compute_business_action_idempotency_key(
    *,
    project_id: str,
    change_id: int,
    connector_id: str,
    metadata: OperationalActionMetadata,
    target_binding_id: str | None = None,
) -> str:
    payload = {
        "project_id": project_id,
        "change_id": change_id,
        "connector_id": connector_id,
        "target_binding_id": target_binding_id,
        "action_type": metadata.proposed_action.type,
        "application": metadata.application.model_dump(mode="json"),
        "payload": metadata.proposed_action.payload,
    }
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    return f"{project_id}:{change_id}:{connector_id}:{digest[:32]}"


def _build_execution_request(
    *,
    project_id: str,
    proposal_id: int,
    change_id: int,
    connector_id: str,
    metadata: OperationalActionMetadata,
    raw_metadata: Mapping[str, object],
    description: str,
    approved_by: str,
    idempotency_key: str,
    target_binding: ConnectorTargetBinding | None,
) -> BusinessActionExecutionRequest:
    return BusinessActionExecutionRequest(
        project_id=project_id,
        proposal_id=str(proposal_id),
        change_id=str(change_id),
        connector_id=connector_id,
        action_type=metadata.proposed_action.type,
        target=cast(JsonMap, metadata.proposed_action.target.model_dump(mode="json")),
        payload=metadata.proposed_action.payload,
        idempotency_key=idempotency_key,
        approved_by=approved_by,
        approved_at=datetime.now(UTC),
        metadata=cast(JsonMap, dict(raw_metadata)),
        description=description,
        target_binding_id=target_binding.binding_id if target_binding else None,
        capability_id=target_binding.capability_id if target_binding else None,
        credential_handle=target_binding.credential_ref if target_binding else None,
    )


def _attempt_count(row: Mapping[str, object]) -> int:
    value = row.get("attempt_count")
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return 0


def _string_list(value: object) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value]
    return []


def _required_int(value: object, label: str) -> int:
    if isinstance(value, bool):
        raise OperationalActionSchemaError(f"{label} must be an integer")
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    raise OperationalActionSchemaError(f"{label} must be an integer")


def _sanitize_error_detail(value: str | None) -> str:
    if not value:
        return "Operational execution failed."
    return _SANITIZER.sanitize(value)
