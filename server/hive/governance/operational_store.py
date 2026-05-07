"""Scoped store for first-class operational action records.

This store is the compatibility bridge between governed ``AgentChange`` review
records and product-grade operational findings, proposals, executions, and
audit events.  It keeps business-specific labels inside metadata/payload JSON
instead of introducing vertical tables or enums.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import cast

from packages.shared.api_types import JsonMap, JsonValue

from hive.db.scoped import ScopedDB
from hive.governance.operational_actions import (
    OPERATIONAL_ACTION_SCHEMA,
    OperationalActionMetadata,
    OperationalActionSchemaError,
    parse_operational_action_metadata,
    validate_operational_action_metadata,
)
from hive.governance.operational_policy import ApprovalPolicy, evaluate_approval_policy
from hive.security.memory_sanitizer import MemorySanitizer

_SANITIZER = MemorySanitizer()


@dataclass(frozen=True)
class OperationalMaterializationResult:
    """Rows created or linked for one governed operational action proposal."""

    finding_id: int
    proposal_id: int
    created_finding: bool
    created_proposal: bool


class OperationalActionStore:
    """Persist and read operational action records through a project-scoped DB."""

    def __init__(self, db: ScopedDB) -> None:
        self.db = db

    async def materialize_from_change(
        self,
        *,
        change_id: int,
        metadata: Mapping[str, object],
        status: str = "pending",
        approval_policy: ApprovalPolicy | None = None,
    ) -> OperationalMaterializationResult:
        """Create/link first-class finding and proposal records for metadata."""
        operational_action = validate_operational_action_metadata(metadata)
        finding_key = _finding_key(operational_action)
        proposal_key = _proposal_key(operational_action)

        finding_rows = await self.db.query("operational_findings", finding_key=finding_key)
        created_finding = False
        if finding_rows:
            finding_id = _required_int(finding_rows[0].get("id"), "finding id")
        else:
            finding_row = await self.db.insert(
                "operational_findings",
                finding_key=finding_key,
                source_pack_id=_pack_id(operational_action),
                rule_id=operational_action.finding.type,
                title=operational_action.finding.title,
                summary=operational_action.finding.summary,
                severity=operational_action.finding.severity,
                confidence=Decimal(str(operational_action.finding.confidence)),
                subject_kind=operational_action.finding.subject.kind,
                subject_label=operational_action.finding.subject.label,
                status="open",
                evidence=_evidence_json(operational_action),
                extra=_finding_extra_json(operational_action),
            )
            finding_id = _required_int(finding_row.get("id"), "finding id")
            created_finding = True

        proposal_rows = await self.db.query("operational_action_proposals", proposal_key=proposal_key)
        created_proposal = False
        if proposal_rows:
            proposal_id = _required_int(proposal_rows[0].get("id"), "proposal id")
            await self.db.update_one(
                "operational_action_proposals",
                proposal_id,
                finding_id=finding_id,
                change_id=change_id,
                status=status,
                approval_policy=_approval_policy_json(operational_action, policy=approval_policy),
                updated_at=datetime.now(UTC).replace(tzinfo=None),
            )
        else:
            proposal_row = await self.db.insert(
                "operational_action_proposals",
                finding_id=finding_id,
                change_id=change_id,
                proposal_key=proposal_key,
                action_type=operational_action.proposed_action.type,
                title=operational_action.proposed_action.title,
                summary=operational_action.proposed_action.summary,
                target=cast(JsonMap, operational_action.proposed_action.target.model_dump(mode="json")),
                payload=_proposal_payload_json(operational_action),
                approval_policy=_approval_policy_json(operational_action, policy=approval_policy),
                status=status,
            )
            proposal_id = _required_int(proposal_row.get("id"), "proposal id")
            created_proposal = True

        await self.create_audit_event(
            proposal_id=proposal_id,
            change_id=change_id,
            event_type="proposal_materialized",
            message="Operational action proposal linked to governed change.",
            metadata={
                "proposal_schema": OPERATIONAL_ACTION_SCHEMA,
                "created_finding": created_finding,
                "created_proposal": created_proposal,
            },
        )

        return OperationalMaterializationResult(
            finding_id=finding_id,
            proposal_id=proposal_id,
            created_finding=created_finding,
            created_proposal=created_proposal,
        )

    async def materialize_legacy_change_row(self, row: Mapping[str, object]) -> OperationalMaterializationResult | None:
        """Best-effort materialization for legacy rows that predate first-class tables."""
        metadata = row.get("proposal_metadata")
        parsed = parse_operational_action_metadata(metadata)
        if not parsed.is_valid or parsed.metadata is None:
            return None
        change_id = _required_int(row.get("id"), "change id")
        return await self.materialize_from_change(
            change_id=change_id,
            metadata=parsed.metadata.to_json_map(),
            status=str(row.get("status") or "pending"),
        )

    async def update_proposals_for_change(
        self,
        *,
        change_id: int,
        status: str,
        actor_id: str | None,
        message: str,
        metadata: Mapping[str, object] | None = None,
    ) -> None:
        """Update proposal status for a governed change and record an audit event."""
        proposal_rows = await self.db.query("operational_action_proposals", change_id=change_id)
        for row in proposal_rows:
            proposal_id = _required_int(row.get("id"), "proposal id")
            await self.db.update_one(
                "operational_action_proposals",
                proposal_id,
                status=status,
                updated_at=datetime.now(UTC).replace(tzinfo=None),
            )
            await self.create_audit_event(
                proposal_id=proposal_id,
                change_id=change_id,
                event_type=f"proposal_{status}",
                actor_id=actor_id,
                message=message,
                metadata=metadata or {},
            )

    async def update_proposal_status(
        self,
        proposal_id: int,
        *,
        status: str,
        actor_id: str | None,
        message: str,
        metadata: Mapping[str, object] | None = None,
    ) -> None:
        """Update one proposal status and record the lifecycle event."""
        await self.db.update_one(
            "operational_action_proposals",
            proposal_id,
            status=status,
            updated_at=datetime.now(UTC).replace(tzinfo=None),
        )
        await self.create_audit_event(
            proposal_id=proposal_id,
            event_type=f"proposal_{status}",
            actor_id=actor_id,
            message=message,
            metadata=dict(metadata or {}),
        )

    async def find_execution_by_idempotency_key(self, idempotency_key: str) -> dict[str, object] | None:
        rows = await self.db.query("operational_action_executions", idempotency_key=idempotency_key)
        return rows[0] if rows else None

    async def create_execution(
        self,
        *,
        proposal_id: int,
        change_id: int | None,
        connector_id: str,
        idempotency_key: str,
        status: str = "queued",
        dry_run_result: JsonMap | None = None,
        result: JsonMap | None = None,
        external_ref: JsonMap | None = None,
        affected_paths: list[str] | None = None,
        error_detail: str | None = None,
        attempt_count: int = 0,
        completed_at: datetime | None = None,
    ) -> dict[str, object]:
        existing = await self.db.query("operational_action_executions", idempotency_key=idempotency_key)
        if existing:
            return existing[0]
        row = await self.db.insert(
            "operational_action_executions",
            proposal_id=proposal_id,
            change_id=change_id,
            connector_id=connector_id,
            idempotency_key=idempotency_key,
            status=status,
            dry_run_result=dry_run_result,
            result=result,
            external_ref=external_ref,
            affected_paths=affected_paths,
            error_detail=_sanitize_error_detail(error_detail),
            attempt_count=attempt_count,
            completed_at=completed_at,
        )
        await self.create_audit_event(
            proposal_id=proposal_id,
            execution_id=_required_int(row.get("id"), "execution id"),
            change_id=change_id,
            event_type="execution_created",
            message=f"Execution record created for connector {connector_id}.",
            metadata={"status": status, "connector_id": connector_id},
        )
        return row

    async def update_execution(
        self,
        execution_id: int,
        *,
        status: str,
        dry_run_result: JsonMap | None = None,
        result: JsonMap | None = None,
        external_ref: JsonMap | None = None,
        affected_paths: list[str] | None = None,
        error_detail: str | None = None,
        attempt_count: int | None = None,
        completed_at: datetime | None = None,
    ) -> None:
        update_data: dict[str, object] = {
            "status": status,
            "updated_at": datetime.now(UTC).replace(tzinfo=None),
        }
        optional_values: dict[str, object | None] = {
            "dry_run_result": dry_run_result,
            "result": result,
            "external_ref": external_ref,
            "affected_paths": affected_paths,
            "error_detail": _sanitize_error_detail(error_detail),
            "attempt_count": attempt_count,
            "completed_at": completed_at,
        }
        update_data.update({key: value for key, value in optional_values.items() if value is not None})
        await self.db.update_one("operational_action_executions", execution_id, **update_data)
        execution_row = await self.db.get_by_id("operational_action_executions", execution_id)
        proposal_id = (
            _required_int(execution_row.get("proposal_id"), "proposal id")
            if execution_row is not None and execution_row.get("proposal_id") is not None
            else None
        )
        change_id = (
            _required_int(execution_row.get("change_id"), "change id")
            if execution_row is not None and execution_row.get("change_id") is not None
            else None
        )
        await self.create_audit_event(
            proposal_id=proposal_id,
            execution_id=execution_id,
            change_id=change_id,
            event_type=f"execution_{status}",
            message=f"Execution moved to {status}.",
            metadata=_execution_audit_metadata(execution_row, status=status),
        )

    async def create_audit_event(
        self,
        *,
        event_type: str,
        message: str,
        proposal_id: int | None = None,
        execution_id: int | None = None,
        change_id: int | None = None,
        actor_id: str | None = None,
        metadata: Mapping[str, JsonValue] | None = None,
    ) -> dict[str, object]:
        return await self.db.insert(
            "operational_action_audit_events",
            proposal_id=proposal_id,
            execution_id=execution_id,
            change_id=change_id,
            event_type=event_type,
            actor_id=actor_id,
            message=message,
            extra=dict(metadata or {}),
        )

    async def list_findings(self, *, status: str | None = None) -> list[dict[str, object]]:
        filters = {"status": status} if status else {}
        rows = await self.db.query("operational_findings", **filters)
        return sorted(rows, key=_created_sort_key, reverse=True)

    async def get_finding(self, finding_id: int) -> dict[str, object] | None:
        return await self.db.get_by_id("operational_findings", finding_id)

    async def list_proposals(self, *, status: str | None = None) -> list[dict[str, object]]:
        filters = {"status": status} if status else {}
        rows = await self.db.query("operational_action_proposals", **filters)
        return sorted(rows, key=_created_sort_key, reverse=True)

    async def get_proposal(self, proposal_id: int) -> dict[str, object] | None:
        return await self.db.get_by_id("operational_action_proposals", proposal_id)

    async def list_executions(
        self,
        *,
        proposal_id: int | None = None,
        status: str | None = None,
    ) -> list[dict[str, object]]:
        filters: dict[str, object] = {}
        if proposal_id is not None:
            filters["proposal_id"] = proposal_id
        if status:
            filters["status"] = status
        rows = await self.db.query("operational_action_executions", **filters)
        return sorted(rows, key=_created_sort_key, reverse=True)

    async def latest_execution_for_proposal(self, proposal_id: int) -> dict[str, object] | None:
        rows = await self.list_executions(proposal_id=proposal_id)
        return rows[0] if rows else None

    async def list_audit_events(
        self,
        *,
        proposal_id: int | None = None,
        execution_id: int | None = None,
        change_id: int | None = None,
    ) -> list[dict[str, object]]:
        filters: dict[str, object] = {}
        if proposal_id is not None:
            filters["proposal_id"] = proposal_id
        if execution_id is not None:
            filters["execution_id"] = execution_id
        if change_id is not None:
            filters["change_id"] = change_id
        rows = await self.db.query("operational_action_audit_events", **filters)
        return sorted(rows, key=_created_sort_key)

    async def list_legacy_changes_without_proposals(self) -> list[dict[str, object]]:
        proposal_rows = await self.db.query("operational_action_proposals")
        linked_change_ids = {
            _required_int(row.get("change_id"), "change id")
            for row in proposal_rows
            if row.get("change_id") is not None
        }
        change_rows = await self.db.query("agent_changes", change_type="business_action")
        legacy_rows = []
        for row in change_rows:
            change_id = _required_int(row.get("id"), "change id")
            if change_id not in linked_change_ids:
                legacy_rows.append(row)
        return sorted(legacy_rows, key=_created_sort_key, reverse=True)


def _proposal_payload_json(metadata: OperationalActionMetadata) -> JsonMap:
    payload = dict(metadata.proposed_action.payload)
    payload["application"] = cast(JsonMap, metadata.application.model_dump(mode="json"))
    payload["proposal_schema"] = metadata.proposal_schema
    return cast(JsonMap, payload)


def _approval_policy_json(metadata: OperationalActionMetadata, *, policy: ApprovalPolicy | None = None) -> JsonMap:
    resolved_policy = policy or ApprovalPolicy(approval_required=metadata.proposed_action.requires_approval)
    if resolved_policy.approval_required != metadata.proposed_action.requires_approval:
        resolved_policy = resolved_policy.model_copy(
            update={"approval_required": metadata.proposed_action.requires_approval}
        )
    decision = evaluate_approval_policy(
        policy=resolved_policy,
        severity=metadata.finding.severity,
        connector_supports_external_write=False,
    )
    return {
        "approval_required": decision.approval_required,
        "auto_apply_allowed": decision.auto_apply_allowed,
        "required_role": decision.required_role,
        "blockers": decision.blockers,
        "explanation": decision.explanation,
        "policy": resolved_policy.model_dump(mode="json"),
    }


def _evidence_json(metadata: OperationalActionMetadata) -> JsonMap:
    return cast(JsonMap, metadata.evidence_packet.model_dump(mode="json"))


def _finding_extra_json(metadata: OperationalActionMetadata) -> JsonMap:
    return {
        "proposal_schema": metadata.proposal_schema,
        "display": cast(JsonMap, metadata.display.model_dump(mode="json")),
    }


def _finding_key(metadata: OperationalActionMetadata) -> str:
    return _bounded_key(
        "finding",
        _pack_id(metadata),
        metadata.finding.type,
        metadata.evidence_packet.source_signal_ids,
    )


def _proposal_key(metadata: OperationalActionMetadata) -> str:
    return _bounded_key(
        "proposal",
        _pack_id(metadata),
        metadata.finding.type,
        metadata.proposed_action.type,
        metadata.evidence_packet.source_signal_ids,
    )


def _bounded_key(prefix: str, *parts: object) -> str:
    raw = ":".join(_stringify_key_part(part) for part in parts)
    value = f"{prefix}:{raw}"
    if len(value) <= 128:
        return value
    import hashlib

    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:24]
    return f"{prefix}:sha256:{digest}"


def _stringify_key_part(part: object) -> str:
    if isinstance(part, list):
        return ",".join(str(item) for item in sorted(part, key=lambda value: str(value)))
    text = str(part or "unknown").strip()
    return text.replace(":", "_") or "unknown"


def _pack_id(metadata: OperationalActionMetadata) -> str:
    for key in ("operational_pack_id", "demo_pack_id"):
        value = metadata.proposed_action.payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return "operational"


def _created_sort_key(row: Mapping[str, object]) -> datetime:
    value = row.get("created_at")
    if isinstance(value, datetime):
        return value
    return datetime.min


def _required_int(value: object, label: str) -> int:
    if isinstance(value, bool):
        raise OperationalActionSchemaError(f"{label} must be an integer")
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    raise OperationalActionSchemaError(f"{label} must be an integer")


def _execution_audit_metadata(row: Mapping[str, object] | None, *, status: str) -> JsonMap:
    metadata: JsonMap = {"status": status}
    if row is None:
        return metadata

    connector_id = _string_value(row.get("connector_id"))
    if connector_id:
        metadata["connector_id"] = connector_id

    attempt_count = row.get("attempt_count")
    if isinstance(attempt_count, int) and not isinstance(attempt_count, bool):
        metadata["attempt_count"] = attempt_count

    target_binding_id = _target_binding_id_from_execution(row)
    if target_binding_id:
        metadata["target_binding_id"] = target_binding_id

    external_ref = _safe_external_ref(row.get("external_ref"))
    if external_ref:
        metadata["external_ref"] = external_ref

    return metadata


def _target_binding_id_from_execution(row: Mapping[str, object]) -> str:
    result = _mapping_value(row.get("result"))
    target_binding_id = _string_value(result.get("target_binding_id"))
    if target_binding_id:
        return target_binding_id

    dry_run = _mapping_value(row.get("dry_run_result"))
    preview = _mapping_value(dry_run.get("redacted_payload_preview"))
    return _string_value(preview.get("target_binding_id"))


def _safe_external_ref(value: object) -> JsonMap:
    ref = _mapping_value(value)
    safe: JsonMap = {}
    for key in ("system", "id", "external_id", "ref_id", "label"):
        ref_value = _string_value(ref.get(key))
        if ref_value and not _looks_secret_like(ref_value):
            safe[key] = ref_value
    return safe


def _mapping_value(value: object) -> Mapping[str, object]:
    return value if isinstance(value, Mapping) else {}


def _string_value(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def _looks_secret_like(value: str) -> bool:
    lowered = value.lower()
    return any(marker in lowered for marker in ("secret", "token", "apikey", "api_key", "sk_live", "sk-"))


def _sanitize_error_detail(value: str | None) -> str | None:
    if value is None:
        return None
    return _SANITIZER.sanitize(value)
