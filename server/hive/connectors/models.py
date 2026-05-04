"""Typed connector substrate models for OpenHive integrations."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, Protocol

from packages.shared.api_types import JsonMap
from pydantic import BaseModel, ConfigDict, Field

ConnectorType = Literal["source", "action", "publish"]


class ConnectorDescriptor(BaseModel):
    """Safe metadata for a connector that can be shown in admin surfaces."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    connector_id: str
    connector_type: ConnectorType
    display_name: str
    capabilities: list[str] = Field(default_factory=list)
    supports_dry_run: bool
    supports_idempotency: bool
    supports_status_sync: bool
    external_write: bool
    credential_classes: list[str] = Field(default_factory=list)


class ConnectorTargetBinding(BaseModel):
    """Project-scoped binding between a connector capability and an allowed target."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    binding_id: str
    project_id: str
    connector_id: str
    capability_id: str
    target_type: str
    target_ref: JsonMap = Field(default_factory=dict)
    display_name: str
    allowed_actions: list[str] = Field(default_factory=list)
    approval_policy_ref: str | None = None
    credential_ref: str | None = None
    enabled: bool = True


class ConnectorExecutionContext(BaseModel):
    """Credential-free connector execution context for one approved side effect."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    project_id: str
    connector_id: str
    target_binding_id: str
    capability_id: str
    credential_handle: str | None = None
    idempotency_key: str
    actor_id: str
    dry_run_only: bool = False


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
    target_binding_id: str | None = None
    capability_id: str | None = None
    credential_handle: str | None = None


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


class ConnectorOutcomeSyncRequest(BaseModel):
    """Credential-free status sync request for one external execution ref."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    project_id: str
    execution_id: str
    proposal_id: str | None = None
    connector_id: str
    external_ref: JsonMap | None = None
    target_binding_id: str | None = None
    credential_handle: str | None = None


class ConnectorOutcomeSyncResult(BaseModel):
    """Redacted connector-observed outcome state safe to persist."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    status: str = Field(min_length=1, max_length=32)
    summary: str | None = None
    external_ref: JsonMap | None = None
    observed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    metadata: JsonMap = Field(default_factory=dict)


class BusinessActionConnector(Protocol):
    """Runtime interface for connectors that execute approved business actions."""

    connector_id: str
    supports_external_write: bool

    def dry_run(self, request: BusinessActionExecutionRequest) -> BusinessActionDryRunResult: ...

    def execute(self, request: BusinessActionExecutionRequest) -> BusinessActionExecutionResult: ...


class OutcomeSyncConnector(Protocol):
    """Optional connector interface for syncing external execution status."""

    connector_id: str

    def sync_outcome(self, request: ConnectorOutcomeSyncRequest) -> ConnectorOutcomeSyncResult: ...


class ConnectorFactoryContext(BaseModel):
    """Context passed to registry factories without exposing raw credentials."""

    model_config = ConfigDict(extra="forbid", frozen=True, arbitrary_types_allowed=True)

    project_id: str
    workspace: Path
    target_binding: ConnectorTargetBinding
