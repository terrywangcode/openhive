"""Built-in safe local connector for approved operational actions."""

from __future__ import annotations

import subprocess
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path

from hive.connectors.models import (
    BusinessActionDryRunResult,
    BusinessActionExecutionRequest,
    BusinessActionExecutionResult,
    ConnectorDescriptor,
    ConnectorTargetBinding,
)
from hive.connectors.registry import ConnectorRegistry

LOCAL_RECORD_CONNECTOR_ID = "local_record"
LOCAL_RECORD_CAPABILITY_ID = "local_record.action"
LOCAL_RECORD_TARGET_BINDING_ID = "local_record.default"
LOCAL_RECORD_ALLOWED_ACTION = "record_approved_action"

LOCAL_RECORD_DESCRIPTOR = ConnectorDescriptor(
    connector_id=LOCAL_RECORD_CONNECTOR_ID,
    connector_type="action",
    display_name="Local approval record",
    capabilities=[LOCAL_RECORD_CAPABILITY_ID],
    supports_dry_run=True,
    supports_idempotency=True,
    supports_status_sync=False,
    external_write=False,
    credential_classes=[],
)


class LocalRecordConnector:
    """Safe connector that records approved actions in the project workspace."""

    connector_id = LOCAL_RECORD_CONNECTOR_ID
    supports_external_write = False

    def __init__(
        self,
        *,
        project_id: str,
        workspace: Path,
        target_binding: ConnectorTargetBinding | None = None,
    ) -> None:
        self.project_id = project_id
        self.workspace = workspace
        self.target_binding = target_binding or default_local_record_target_binding(project_id)

    def dry_run(self, request: BusinessActionExecutionRequest) -> BusinessActionDryRunResult:
        from hive.governance.operational_actions import validate_operational_action_metadata

        metadata = validate_operational_action_metadata(request.metadata)
        self._validate_target_binding(request, application_action=metadata.application.action)
        return BusinessActionDryRunResult(
            connector_id=self.connector_id,
            would_execute=True,
            summary=f"Append approval record to {metadata.application.path}.",
            redacted_payload_preview={
                "path": metadata.application.path,
                "mode": metadata.application.mode,
                "target_binding_id": self.target_binding.binding_id,
            },
            risk_notes=["local workspace write only"],
        )

    def execute(self, request: BusinessActionExecutionRequest) -> BusinessActionExecutionResult:
        from hive.governance.operational_actions import validate_operational_action_metadata

        metadata = validate_operational_action_metadata(request.metadata)
        self._validate_target_binding(request, application_action=metadata.application.action)
        application = metadata.application
        if application.action != LOCAL_RECORD_ALLOWED_ACTION:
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
            redacted_result={
                "path": relative_path,
                "mode": application.mode,
                "target_binding_id": self.target_binding.binding_id,
            },
            commit_hash=commit_hash,
        )

    def _validate_target_binding(
        self,
        request: BusinessActionExecutionRequest,
        *,
        application_action: str,
    ) -> None:
        if not self.target_binding.enabled:
            from hive.governance.operational_execution import OperationalExecutionError

            raise OperationalExecutionError("Connector target binding is disabled.")
        if self.target_binding.project_id != self.project_id or request.project_id != self.project_id:
            from hive.governance.operational_execution import OperationalExecutionError

            raise OperationalExecutionError("Connector target binding project does not match execution project.")
        if self.target_binding.connector_id != self.connector_id or request.connector_id != self.connector_id:
            from hive.governance.operational_execution import OperationalExecutionError

            raise OperationalExecutionError("Connector target binding does not match connector.")
        if self.target_binding.capability_id != LOCAL_RECORD_CAPABILITY_ID:
            from hive.governance.operational_execution import OperationalExecutionError

            raise OperationalExecutionError("Connector target binding capability is not allowed for local_record.")
        if application_action not in self.target_binding.allowed_actions:
            from hive.governance.operational_execution import OperationalExecutionError

            raise OperationalExecutionError("Connector target binding does not allow this action.")
        if request.target_binding_id and request.target_binding_id != self.target_binding.binding_id:
            from hive.governance.operational_execution import OperationalExecutionError

            raise OperationalExecutionError("Execution request target binding does not match connector binding.")

    def _resolve_project_relative_path(self, relative_path: str) -> tuple[Path, str]:
        candidate = Path(relative_path)
        clean_parts = [part for part in candidate.parts if part not in {"", "."}]
        if candidate.is_absolute() or not clean_parts or ".." in clean_parts:
            from hive.governance.operational_execution import OperationalExecutionError

            raise OperationalExecutionError(
                "Business action application path must stay inside the project workspace."
            )
        normalized = Path(*clean_parts)
        resolved_project = self._project_dir.resolve()
        resolved_target = (self._project_dir / normalized).resolve()
        if resolved_target != resolved_project and resolved_project not in resolved_target.parents:
            from hive.governance.operational_execution import OperationalExecutionError

            raise OperationalExecutionError("Business action application path escapes the project workspace.")
        return resolved_target, normalized.as_posix()

    @property
    def _project_dir(self) -> Path:
        return self.workspace / self.project_id


def default_local_record_target_binding(project_id: str) -> ConnectorTargetBinding:
    """Return the safe synthesized target binding for local workspace writes."""
    return ConnectorTargetBinding(
        binding_id=LOCAL_RECORD_TARGET_BINDING_ID,
        project_id=project_id,
        connector_id=LOCAL_RECORD_CONNECTOR_ID,
        capability_id=LOCAL_RECORD_CAPABILITY_ID,
        target_type="project_workspace",
        target_ref={"scope": "project_workspace"},
        display_name="Project workspace approval record",
        allowed_actions=[LOCAL_RECORD_ALLOWED_ACTION],
        credential_ref=None,
        enabled=True,
    )


def build_default_connector_registry() -> ConnectorRegistry:
    """Build a registry with built-in scenario-agnostic connectors."""
    from hive.connectors.feishu_source import (
        FEISHU_GROUP_MESSAGE_SOURCE_DESCRIPTOR,
        FeishuGroupMessageSourceConnector,
    )
    from hive.connectors.fixture_action import (
        FIXTURE_EXTERNAL_ACTION_DESCRIPTOR,
        fixture_external_action_factory,
    )
    from hive.connectors.fixture_publish import FIXTURE_PUBLISH_DESCRIPTOR, fixture_publish_factory
    from hive.connectors.source import FIXTURE_SOURCE_DESCRIPTOR, FixtureSourceConnector

    registry = ConnectorRegistry()
    registry.register_source_connector(FEISHU_GROUP_MESSAGE_SOURCE_DESCRIPTOR, FeishuGroupMessageSourceConnector)
    registry.register_source_connector(FIXTURE_SOURCE_DESCRIPTOR, FixtureSourceConnector)
    registry.register_action_connector(
        LOCAL_RECORD_DESCRIPTOR,
        lambda context: LocalRecordConnector(
            project_id=context.project_id,
            workspace=context.workspace,
            target_binding=context.target_binding,
        ),
    )
    registry.register_action_connector(FIXTURE_EXTERNAL_ACTION_DESCRIPTOR, fixture_external_action_factory)
    registry.register_action_connector(FIXTURE_PUBLISH_DESCRIPTOR, fixture_publish_factory)
    return registry


def render_business_action_record(
    *,
    change_id: int,
    description: str,
    metadata: Mapping[str, object],
) -> str:
    from hive.governance.operational_actions import validate_operational_action_metadata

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
