"""Fixture external action connector for tested writeback safety semantics."""

from __future__ import annotations

from typing import Literal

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

FIXTURE_EXTERNAL_ACTION_CONNECTOR_ID = "fixture.external_action"
FIXTURE_EXTERNAL_ACTION_CAPABILITY_ID = "fixture.action.create"
FIXTURE_EXTERNAL_ALLOWED_ACTION = "fixture.action.create"

FIXTURE_EXTERNAL_ACTION_DESCRIPTOR = ConnectorDescriptor(
    connector_id=FIXTURE_EXTERNAL_ACTION_CONNECTOR_ID,
    connector_type="action",
    display_name="Fixture external action",
    capabilities=[FIXTURE_EXTERNAL_ACTION_CAPABILITY_ID],
    supports_dry_run=True,
    supports_idempotency=True,
    supports_status_sync=True,
    external_write=True,
    credential_classes=["fixture_handle"],
)


class FixtureExternalActionConnector:
    """Safe fake external connector used to prove writeback controls without a live tenant."""

    connector_id = FIXTURE_EXTERNAL_ACTION_CONNECTOR_ID
    supports_external_write = True

    def __init__(self, *, project_id: str, target_binding: ConnectorTargetBinding) -> None:
        self.project_id = project_id
        self.target_binding = target_binding

    def dry_run(self, request: BusinessActionExecutionRequest) -> BusinessActionDryRunResult:
        self._validate_request(request)
        return BusinessActionDryRunResult(
            connector_id=self.connector_id,
            would_execute=True,
            summary=f"Would create fixture external action for {request.action_type}.",
            redacted_payload_preview={
                "target_binding_id": self.target_binding.binding_id,
                "target_type": self.target_binding.target_type,
                "action_type": request.action_type,
            },
            risk_notes=["fixture external write only", "requires target binding and idempotency key"],
        )

    def execute(self, request: BusinessActionExecutionRequest) -> BusinessActionExecutionResult:
        self._validate_request(request)
        synthetic_external_id = f"fixture-{request.idempotency_key.rsplit(':', 1)[-1]}"
        simulated_status = _fixture_execution_status(self.target_binding)
        if simulated_status != "succeeded":
            return BusinessActionExecutionResult(
                status=simulated_status,
                summary=f"Fixture external action simulated {simulated_status}.",
                external_ref={"system": self.connector_id, "id": synthetic_external_id},
                affected_paths=[],
                redacted_result={
                    "target_binding_id": self.target_binding.binding_id,
                    "target_type": self.target_binding.target_type,
                    "external_id": synthetic_external_id,
                    "simulated_status": simulated_status,
                },
                error_detail=f"Fixture external action simulated {simulated_status}.",
            )
        return BusinessActionExecutionResult(
            status="succeeded",
            summary=f"Fixture external action created for {request.action_type}.",
            external_ref={"system": self.connector_id, "id": synthetic_external_id},
            affected_paths=[],
            redacted_result={
                "target_binding_id": self.target_binding.binding_id,
                "target_type": self.target_binding.target_type,
                "external_id": synthetic_external_id,
            },
        )

    def sync_outcome(self, request: ConnectorOutcomeSyncRequest) -> ConnectorOutcomeSyncResult:
        if request.project_id != self.project_id or request.connector_id != self.connector_id:
            from hive.governance.operational_execution import OperationalExecutionError

            raise OperationalExecutionError("Fixture status sync request does not match connector binding project.")
        fixture_status = self.target_binding.target_ref.get("fixture_status", "resolved")
        status = fixture_status if isinstance(fixture_status, str) and fixture_status else "resolved"
        return ConnectorOutcomeSyncResult(
            status=status,
            summary=f"Fixture external action status synced as {status}.",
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
        if self.target_binding.capability_id != FIXTURE_EXTERNAL_ACTION_CAPABILITY_ID:
            raise OperationalExecutionError("Connector target binding capability is not allowed for fixture connector.")
        if not self.target_binding.enabled:
            raise OperationalExecutionError("Connector target binding is disabled.")
        if FIXTURE_EXTERNAL_ALLOWED_ACTION not in self.target_binding.allowed_actions:
            raise OperationalExecutionError("Connector target binding does not allow fixture action creation.")
        if request.target_binding_id != self.target_binding.binding_id:
            raise OperationalExecutionError("Execution request target binding does not match connector binding.")
        if not request.idempotency_key:
            raise OperationalExecutionError("Fixture connector requires an idempotency key.")


def fixture_external_action_factory(context: ConnectorFactoryContext) -> FixtureExternalActionConnector:
    return FixtureExternalActionConnector(project_id=context.project_id, target_binding=context.target_binding)


def _fixture_execution_status(target_binding: ConnectorTargetBinding) -> Literal["succeeded", "failed", "retryable"]:
    value = target_binding.target_ref.get("fixture_execute_status", "succeeded")
    if value == "failed" or value == "retryable":
        return value
    return "succeeded"
