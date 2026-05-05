"""Fixture publish connector for governed publication safety proof."""

from __future__ import annotations

from hive.connectors.models import (
    BusinessActionDryRunResult,
    BusinessActionExecutionRequest,
    BusinessActionExecutionResult,
    ConnectorDescriptor,
    ConnectorFactoryContext,
    ConnectorOutcomeSyncRequest,
    ConnectorOutcomeSyncResult,
    ConnectorTargetBinding,
)

FIXTURE_PUBLISH_CONNECTOR_ID = "fixture.publish"
FIXTURE_PUBLISH_CAPABILITY_ID = "fixture.publish.create"
FIXTURE_PUBLISH_ALLOWED_ACTION = "publish_artifact"

FIXTURE_PUBLISH_DESCRIPTOR = ConnectorDescriptor(
    connector_id=FIXTURE_PUBLISH_CONNECTOR_ID,
    connector_type="publish",
    display_name="Fixture publish",
    capabilities=[FIXTURE_PUBLISH_CAPABILITY_ID],
    supports_dry_run=True,
    supports_idempotency=True,
    supports_status_sync=True,
    external_write=True,
    credential_classes=["fixture_handle"],
)


class FixturePublishConnector:
    """Safe fake publish connector used without contacting customer-visible systems."""

    connector_id = FIXTURE_PUBLISH_CONNECTOR_ID
    supports_external_write = True

    def __init__(self, *, project_id: str, target_binding: ConnectorTargetBinding) -> None:
        self.project_id = project_id
        self.target_binding = target_binding

    def dry_run(self, request: BusinessActionExecutionRequest) -> BusinessActionDryRunResult:
        self._validate_request(request)
        return BusinessActionDryRunResult(
            connector_id=self.connector_id,
            would_execute=True,
            summary="Would publish fixture artifact after approval.",
            redacted_payload_preview={
                "target_binding_id": self.target_binding.binding_id,
                "target_type": self.target_binding.target_type,
                "action_type": request.action_type,
                "artifact_kind": _safe_artifact_kind(request),
            },
            risk_notes=[
                "fixture publish only",
                "requires target binding, approval, and idempotency key",
            ],
        )

    def execute(self, request: BusinessActionExecutionRequest) -> BusinessActionExecutionResult:
        self._validate_request(request)
        synthetic_external_id = f"fixture-publish-{request.idempotency_key.rsplit(':', 1)[-1]}"
        return BusinessActionExecutionResult(
            status="succeeded",
            summary="Fixture artifact publication recorded.",
            external_ref={"system": self.connector_id, "id": synthetic_external_id},
            affected_paths=[],
            redacted_result={
                "target_binding_id": self.target_binding.binding_id,
                "target_type": self.target_binding.target_type,
                "external_id": synthetic_external_id,
                "artifact_kind": _safe_artifact_kind(request),
            },
        )

    def sync_outcome(self, request: ConnectorOutcomeSyncRequest) -> ConnectorOutcomeSyncResult:
        if request.project_id != self.project_id or request.connector_id != self.connector_id:
            from hive.governance.operational_execution import OperationalExecutionError

            raise OperationalExecutionError("Fixture publish status sync request does not match connector binding.")
        return ConnectorOutcomeSyncResult(
            status="delivered",
            summary="Fixture publish status synced as delivered.",
            external_ref=request.external_ref,
            metadata={
                "target_binding_id": self.target_binding.binding_id,
                "target_type": self.target_binding.target_type,
            },
        )

    def _validate_request(self, request: BusinessActionExecutionRequest) -> None:
        from hive.governance.operational_execution import OperationalExecutionError

        if self.target_binding.project_id != self.project_id or request.project_id != self.project_id:
            raise OperationalExecutionError("Connector target binding project does not match execution project.")
        if self.target_binding.connector_id != self.connector_id or request.connector_id != self.connector_id:
            raise OperationalExecutionError("Connector target binding does not match connector.")
        if self.target_binding.capability_id != FIXTURE_PUBLISH_CAPABILITY_ID:
            raise OperationalExecutionError("Connector target binding capability is not allowed for fixture publish.")
        if not self.target_binding.enabled:
            raise OperationalExecutionError("Connector target binding is disabled.")
        if (
            request.action_type not in self.target_binding.allowed_actions
            and FIXTURE_PUBLISH_ALLOWED_ACTION not in self.target_binding.allowed_actions
        ):
            raise OperationalExecutionError("Connector target binding does not allow fixture publish action.")
        if request.target_binding_id != self.target_binding.binding_id:
            raise OperationalExecutionError("Execution request target binding does not match connector binding.")
        if not request.idempotency_key:
            raise OperationalExecutionError("Fixture publish connector requires an idempotency key.")


def fixture_publish_factory(context: ConnectorFactoryContext) -> FixturePublishConnector:
    return FixturePublishConnector(project_id=context.project_id, target_binding=context.target_binding)


def _safe_artifact_kind(request: BusinessActionExecutionRequest) -> str | None:
    value = request.payload.get("artifact_kind")
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None
