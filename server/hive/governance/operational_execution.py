"""Connector-backed execution for approved operational actions."""

from __future__ import annotations

import hashlib
import json
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, Protocol, cast

from packages.shared.api_types import JsonMap
from pydantic import BaseModel, ConfigDict, Field

from hive.governance.operational_actions import (
    OperationalActionMetadata,
    OperationalActionSchemaError,
    validate_operational_action_metadata,
)
from hive.governance.operational_store import OperationalActionStore


class OperationalExecutionError(Exception):
    """Raised when an approved operational action cannot execute safely."""


class BusinessActionExecutionRequest(BaseModel):
    """Connector request for one approved operational action."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    project_id: str
    proposal_id: str
    change_id: str | None = None
    connector_id: str
    action_type: str
    target: JsonMap = Field(default_factory=dict)
    payload: JsonMap = Field(default_factory=dict)
    idempotency_key: str
    approved_by: str
    approved_at: datetime
    metadata: JsonMap
    description: str


class BusinessActionDryRunResult(BaseModel):
    """Redacted dry-run preview for a connector execution."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    connector_id: str
    would_execute: bool
    summary: str
    redacted_payload_preview: JsonMap = Field(default_factory=dict)
    risk_notes: list[str] = Field(default_factory=list)


class BusinessActionExecutionResult(BaseModel):
    """Connector execution result. Payloads are redacted and safe to persist."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    status: Literal["succeeded", "failed", "retryable"]
    summary: str
    external_ref: JsonMap | None = None
    affected_paths: list[str] = Field(default_factory=list)
    redacted_result: JsonMap = Field(default_factory=dict)
    error_detail: str | None = None
    commit_hash: str | None = None


class BusinessActionConnector(Protocol):
    connector_id: str
    supports_external_write: bool

    def dry_run(self, request: BusinessActionExecutionRequest) -> BusinessActionDryRunResult: ...

    def execute(self, request: BusinessActionExecutionRequest) -> BusinessActionExecutionResult: ...


@dataclass(frozen=True)
class OperationalExecutionOutcome:
    """Governance-facing result for an approved operational action execution."""

    status: Literal["applied", "failed"]
    affected_paths: tuple[str, ...]
    commit_hash: str | None
    details: dict[str, object]
    error_detail: str | None = None


class LocalRecordConnector:
    """Safe connector that records approved actions in the project workspace."""

    connector_id = "local_record"
    supports_external_write = False

    def __init__(self, *, project_id: str, workspace: Path) -> None:
        self.project_id = project_id
        self.workspace = workspace

    def dry_run(self, request: BusinessActionExecutionRequest) -> BusinessActionDryRunResult:
        metadata = validate_operational_action_metadata(request.metadata)
        return BusinessActionDryRunResult(
            connector_id=self.connector_id,
            would_execute=True,
            summary=f"Append approval record to {metadata.application.path}.",
            redacted_payload_preview={"path": metadata.application.path, "mode": metadata.application.mode},
            risk_notes=["local workspace write only"],
        )

    def execute(self, request: BusinessActionExecutionRequest) -> BusinessActionExecutionResult:
        metadata = validate_operational_action_metadata(request.metadata)
        application = metadata.application
        if application.action != "record_approved_action":
            return BusinessActionExecutionResult(
                status="failed",
                summary=f"Unsupported local_record action {application.action!r}.",
                error_detail=f"Unsupported business action application {application.action!r}.",
            )

        action_path, relative_path = self._resolve_project_relative_path(application.path)
        existing = action_path.read_text(encoding="utf-8") if action_path.exists() else ""
        record = render_business_action_record(
            change_id=int(request.change_id or 0),
            description=request.description,
            metadata=request.metadata,
        )
        if application.mode == "append":
            separator = "" if not existing or existing.endswith("\n") else "\n"
            updated = f"{existing}{separator}{record}"
        elif application.mode == "replace":
            updated = record
        else:
            return BusinessActionExecutionResult(
                status="failed",
                summary=f"Unsupported local_record mode {application.mode!r}.",
                error_detail=f"Unsupported business action mode {application.mode!r}.",
            )

        action_path.parent.mkdir(parents=True, exist_ok=True)
        action_path.write_text(updated, encoding="utf-8")
        commit_hash = _git_commit_paths(
            self._project_dir,
            f"governance: apply change #{request.change_id} ({request.description})",
            (action_path,),
        )
        return BusinessActionExecutionResult(
            status="succeeded",
            summary=f"Recorded approved operational action at {relative_path}.",
            external_ref={"system": "local_record", "label": relative_path},
            affected_paths=[relative_path],
            redacted_result={"path": relative_path, "mode": application.mode},
            commit_hash=commit_hash,
        )

    def _resolve_project_relative_path(self, relative_path: str) -> tuple[Path, str]:
        candidate = Path(relative_path)
        clean_parts = [part for part in candidate.parts if part not in {"", "."}]
        if candidate.is_absolute() or not clean_parts or ".." in clean_parts:
            raise OperationalExecutionError(
                "Business action application path must stay inside the project workspace."
            )
        normalized = Path(*clean_parts)
        resolved_project = self._project_dir.resolve()
        resolved_target = (self._project_dir / normalized).resolve()
        if resolved_target != resolved_project and resolved_project not in resolved_target.parents:
            raise OperationalExecutionError("Business action application path escapes the project workspace.")
        return resolved_target, normalized.as_posix()

    @property
    def _project_dir(self) -> Path:
        return self.workspace / self.project_id


class OperationalActionExecutionService:
    """Execute approved operational actions with idempotency and audit records."""

    def __init__(
        self,
        *,
        project_id: str,
        workspace: Path,
        store: OperationalActionStore,
        connector: BusinessActionConnector | None = None,
    ) -> None:
        self.project_id = project_id
        self.store = store
        self.connector = connector or LocalRecordConnector(project_id=project_id, workspace=workspace)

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
        idempotency_key = compute_business_action_idempotency_key(
            project_id=self.project_id,
            change_id=change_id,
            connector_id=self.connector.connector_id,
            metadata=operational_action,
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
                    "connector_id": self.connector.connector_id,
                    "execution_id": _required_int(existing_execution.get("id"), "execution id"),
                    "idempotency_key": idempotency_key,
                    "idempotent_replay": True,
                },
            )

        execution = existing_execution or await self.store.create_execution(
            proposal_id=materialized.proposal_id,
            change_id=change_id,
            connector_id=self.connector.connector_id,
            idempotency_key=idempotency_key,
            status="queued",
        )
        execution_id = _required_int(execution.get("id"), "execution id")
        request = _build_execution_request(
            project_id=self.project_id,
            proposal_id=materialized.proposal_id,
            change_id=change_id,
            connector_id=self.connector.connector_id,
            metadata=operational_action,
            raw_metadata=metadata,
            description=description,
            approved_by=approved_by,
            idempotency_key=idempotency_key,
        )
        attempt_count = _attempt_count(execution) + 1
        try:
            dry_run = self.connector.dry_run(request)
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
            result = self.connector.execute(request)
        except Exception as exc:
            await self._mark_execution_failed(
                execution_id=execution_id,
                proposal_id=materialized.proposal_id,
                change_id=change_id,
                approved_by=approved_by,
                error_detail=str(exc),
            )
            if isinstance(exc, OperationalExecutionError):
                raise
            raise OperationalExecutionError(str(exc)) from exc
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
                    "connector_id": self.connector.connector_id,
                    "execution_id": execution_id,
                    "idempotency_key": idempotency_key,
                    "summary": result.summary,
                },
            )

        await self.store.update_execution(
            execution_id,
            status=result.status,
            result=result.redacted_result,
            external_ref=result.external_ref,
            affected_paths=result.affected_paths,
            error_detail=result.error_detail,
            completed_at=completed_at,
        )
        await self.store.update_proposal_status(
            materialized.proposal_id,
            status="failed" if result.status == "failed" else "retryable",
            actor_id=approved_by,
            message=f"Operational action #{materialized.proposal_id} execution did not succeed.",
            metadata={"execution_id": execution_id, "error_detail": result.error_detail},
        )
        raise OperationalExecutionError(result.error_detail or result.summary)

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
        await self.store.update_execution(
            execution_id,
            status="failed",
            result={"exception": "connector_error"},
            error_detail=error_detail,
            completed_at=completed_at,
        )
        await self.store.update_proposal_status(
            proposal_id,
            status="failed",
            actor_id=approved_by,
            message=f"Operational action #{proposal_id} execution failed before connector completion.",
            metadata={"execution_id": execution_id, "change_id": change_id, "error_detail": error_detail},
        )


def compute_business_action_idempotency_key(
    *,
    project_id: str,
    change_id: int,
    connector_id: str,
    metadata: OperationalActionMetadata,
) -> str:
    payload = {
        "project_id": project_id,
        "change_id": change_id,
        "connector_id": connector_id,
        "action_type": metadata.proposed_action.type,
        "application": metadata.application.model_dump(mode="json"),
        "payload": metadata.proposed_action.payload,
    }
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    return f"{project_id}:{change_id}:{connector_id}:{digest[:32]}"


def render_business_action_record(
    *,
    change_id: int,
    description: str,
    metadata: Mapping[str, object],
) -> str:
    operational_action = validate_operational_action_metadata(metadata)
    review_value = metadata.get("review")
    review = review_value if isinstance(review_value, Mapping) else {}
    reviewed_by = str(review.get("approved_by") or "unknown")
    reviewed_at = str(review.get("reviewed_at") or datetime.now(UTC).isoformat())
    comment = review.get("comment")
    evidence_lines = [
        f"  - {excerpt.text}" + (f" ({excerpt.sender})" if excerpt.sender else "")
        for excerpt in operational_action.evidence_packet.excerpts
    ]
    refs = [
        f"  - {ref.label}: {ref.ref_type}/{ref.ref_id}"
        for ref in operational_action.evidence_packet.refs
    ]
    lines = [
        f"## Approved business action #{change_id}: {operational_action.proposed_action.title}",
        "",
        f"- Description: {description}",
        f"- Finding: {operational_action.finding.title}",
        f"- Severity: {operational_action.finding.severity}",
        f"- Subject: {operational_action.finding.subject.label}",
        f"- Confidence: {operational_action.finding.confidence:.2f}",
        f"- Proposed action: {operational_action.proposed_action.summary}",
        f"- Why it matters: {operational_action.evidence_packet.why_it_matters}",
        f"- Approved by: {reviewed_by}",
        f"- Approved at: {reviewed_at}",
    ]
    if isinstance(comment, str) and comment:
        lines.append(f"- Review comment: {comment}")
    if refs:
        lines.extend(["", "Evidence refs:", *refs])
    if evidence_lines:
        lines.extend(["", "Evidence excerpts:", *evidence_lines])
    return "\n".join(lines).rstrip() + "\n"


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
    )


def _git_commit_paths(repo_dir: Path, message: str, paths: tuple[Path, ...]) -> str | None:
    relative_paths = [
        path.relative_to(repo_dir).as_posix() if path.is_absolute() else path.as_posix() for path in paths
    ]
    try:
        subprocess.run(
            ["git", "add", "--", *relative_paths],
            cwd=repo_dir,
            check=True,
            capture_output=True,
        )
        result = subprocess.run(
            ["git", "commit", "-m", message],
            cwd=repo_dir,
            check=True,
            capture_output=True,
            text=True,
        )
    except subprocess.CalledProcessError:
        return None

    line = result.stdout.strip().splitlines()[0] if result.stdout.strip() else ""
    if line.startswith("[") and "]" in line:
        prefix = line.split("]", 1)[0].strip("[")
        parts = prefix.split()
        if len(parts) >= 2:
            return parts[-1]
    return None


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
