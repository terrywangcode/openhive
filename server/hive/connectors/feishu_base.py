"""Feishu Base record connector for governed lifecycle writeback proofs."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from typing import Protocol, cast

import httpx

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

FEISHU_BASE_RECORD_CONNECTOR_ID = "feishu.base.record"
FEISHU_BASE_RECORD_CAPABILITY_ID = "feishu.base.record.lifecycle"
FEISHU_BASE_RECORD_ALLOWED_ACTION = "create_lifecycle_record"
FEISHU_BASE_RECORD_PUBLISH_ACTION = "publish_artifact"
FEISHU_BASE_RECORD_CREDENTIAL_HANDLE = "credential-handle://env/feishu/default"

FEISHU_BASE_RECORD_DESCRIPTOR = ConnectorDescriptor(
    connector_id=FEISHU_BASE_RECORD_CONNECTOR_ID,
    connector_type="action",
    display_name="Feishu Base lifecycle record",
    capabilities=[FEISHU_BASE_RECORD_CAPABILITY_ID],
    supports_dry_run=True,
    supports_idempotency=True,
    supports_status_sync=True,
    external_write=True,
    credential_classes=["feishu.base"],
)


@dataclass(frozen=True)
class FeishuBaseRecordCreateResult:
    """Safe Feishu Base record creation result."""

    record_id: str
    request_id: str | None = None


@dataclass(frozen=True)
class FeishuBaseRecordState:
    """Safe Feishu Base record state used by outcome sync."""

    record_id: str
    fields: Mapping[str, object]
    observed_at: datetime


class FeishuBaseRecordClient(Protocol):
    """External boundary for Feishu Base record lifecycle operations."""

    def create_record(
        self,
        *,
        app_token: str,
        table_id: str,
        fields: Mapping[str, object],
        idempotency_key: str,
    ) -> FeishuBaseRecordCreateResult: ...

    def get_record(self, *, app_token: str, table_id: str, record_id: str) -> FeishuBaseRecordState: ...

    def update_record(
        self,
        *,
        app_token: str,
        table_id: str,
        record_id: str,
        fields: Mapping[str, object],
    ) -> FeishuBaseRecordState: ...


class FeishuBaseRecordConnector:
    """Create and sync one lifecycle record in an explicitly bound Feishu Base table."""

    connector_id = FEISHU_BASE_RECORD_CONNECTOR_ID
    supports_external_write = True

    def __init__(
        self,
        *,
        project_id: str,
        target_binding: ConnectorTargetBinding,
        client: FeishuBaseRecordClient | None = None,
    ) -> None:
        self.project_id = project_id
        self.target_binding = target_binding
        self.client = client or EnvFeishuBaseRecordClient()

    def dry_run(self, request: BusinessActionExecutionRequest) -> BusinessActionDryRunResult:
        self._validate_request(request)
        target = _target_config(self.target_binding)
        fields = _record_fields(request=request, target=target)
        return BusinessActionDryRunResult(
            connector_id=self.connector_id,
            would_execute=True,
            summary="Would create a lifecycle record in the bound Feishu Base table after approval.",
            redacted_payload_preview={
                "target_binding_id": self.target_binding.binding_id,
                "target_type": self.target_binding.target_type,
                "action_type": request.action_type,
                "base_app_id": target.base_app_id,
                "table_id": target.table_id,
                "status_field": target.status_field,
                "initial_status": target.open_status,
                "field_count": len(fields),
            },
            risk_notes=[
                "real Feishu Base writeback",
                "requires approval, idempotency key, scoped target binding, and gateway-held credential handle",
            ],
        )

    def execute(self, request: BusinessActionExecutionRequest) -> BusinessActionExecutionResult:
        self._validate_request(request)
        target = _target_config(self.target_binding)
        created = self.client.create_record(
            app_token=target.base_app_id,
            table_id=target.table_id,
            fields=_record_fields(request=request, target=target),
            idempotency_key=request.idempotency_key,
        )
        return BusinessActionExecutionResult(
            status="succeeded",
            summary="Feishu Base lifecycle record created in the bound table.",
            external_ref={
                "system": self.connector_id,
                "base_app_id": target.base_app_id,
                "table_id": target.table_id,
                "record_id": created.record_id,
            },
            affected_paths=[],
            redacted_result={
                "target_binding_id": self.target_binding.binding_id,
                "target_type": self.target_binding.target_type,
                "base_app_id": target.base_app_id,
                "table_id": target.table_id,
                "record_id": created.record_id,
                "request_id": created.request_id,
                "status": target.open_status,
            },
        )

    def sync_outcome(self, request: ConnectorOutcomeSyncRequest) -> ConnectorOutcomeSyncResult:
        self._validate_sync_request(request)
        target = _target_config(self.target_binding)
        external_ref = request.external_ref or {}
        record_id = _required_external_record_id(external_ref)
        state = self.client.get_record(app_token=target.base_app_id, table_id=target.table_id, record_id=record_id)
        observed_status = _field_text(state.fields, target.status_field) or "unknown"
        normalized_status = _normalize_outcome_status(observed_status, target=target)
        return ConnectorOutcomeSyncResult(
            status=normalized_status,
            summary=f"Feishu Base record status is {observed_status}.",
            external_ref={
                "system": self.connector_id,
                "base_app_id": target.base_app_id,
                "table_id": target.table_id,
                "record_id": state.record_id,
            },
            observed_at=state.observed_at,
            metadata={
                "target_binding_id": self.target_binding.binding_id,
                "target_type": self.target_binding.target_type,
                "record_id": state.record_id,
                "status_field": target.status_field,
                "observed_status": observed_status,
                "outcome_claim": "feishu_base_record_status",
            },
        )

    def _validate_request(self, request: BusinessActionExecutionRequest) -> None:
        from hive.governance.operational_execution import OperationalExecutionError

        if self.target_binding.project_id != self.project_id or request.project_id != self.project_id:
            raise OperationalExecutionError("Connector target binding project does not match execution project.")
        if self.target_binding.connector_id != self.connector_id or request.connector_id != self.connector_id:
            raise OperationalExecutionError("Connector target binding does not match connector.")
        if self.target_binding.capability_id != FEISHU_BASE_RECORD_CAPABILITY_ID:
            raise OperationalExecutionError(
                "Connector target binding capability is not allowed for Feishu Base records."
            )
        if not self.target_binding.enabled:
            raise OperationalExecutionError("Connector target binding is disabled.")
        if request.target_binding_id != self.target_binding.binding_id:
            raise OperationalExecutionError("Execution request target binding does not match connector binding.")
        if (
            request.action_type not in self.target_binding.allowed_actions
            and _optional_str(request.payload.get("connector_action")) not in self.target_binding.allowed_actions
        ):
            raise OperationalExecutionError("Connector target binding does not allow Feishu Base record creation.")
        if request.credential_handle != self.target_binding.credential_ref or request.credential_handle is None:
            raise OperationalExecutionError("Feishu Base record connector requires an opaque credential handle.")
        if not request.idempotency_key:
            raise OperationalExecutionError("Feishu Base record connector requires an idempotency key.")
        _target_config(self.target_binding)

    def _validate_sync_request(self, request: ConnectorOutcomeSyncRequest) -> None:
        from hive.governance.operational_execution import OperationalExecutionError

        if self.target_binding.project_id != self.project_id or request.project_id != self.project_id:
            raise OperationalExecutionError("Connector target binding project does not match outcome sync project.")
        if self.target_binding.connector_id != self.connector_id or request.connector_id != self.connector_id:
            raise OperationalExecutionError("Connector target binding does not match outcome sync connector.")
        if self.target_binding.capability_id != FEISHU_BASE_RECORD_CAPABILITY_ID:
            raise OperationalExecutionError(
                "Connector target binding capability is not allowed for Feishu Base records."
            )
        if not self.target_binding.enabled:
            raise OperationalExecutionError("Connector target binding is disabled.")
        if request.target_binding_id != self.target_binding.binding_id:
            raise OperationalExecutionError("Outcome sync target binding does not match connector binding.")
        if request.credential_handle != self.target_binding.credential_ref or request.credential_handle is None:
            raise OperationalExecutionError("Feishu Base record outcome sync requires an opaque credential handle.")
        _target_config(self.target_binding)


@dataclass(frozen=True)
class _FeishuBaseTargetConfig:
    base_app_id: str
    table_id: str
    title_field: str
    status_field: str
    proof_id_field: str
    summary_field: str
    open_status: str
    resolved_status: str


class EnvFeishuBaseRecordClient:
    """Call Feishu Base APIs using secrets held only in gateway process environment."""

    def __init__(self, *, base_url: str = "https://open.feishu.cn", timeout: float = 20.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def create_record(
        self,
        *,
        app_token: str,
        table_id: str,
        fields: Mapping[str, object],
        idempotency_key: str,
    ) -> FeishuBaseRecordCreateResult:
        with httpx.Client(base_url=self.base_url, timeout=self.timeout, trust_env=False) as client:
            token = self._tenant_access_token(client=client)
            response = client.post(
                f"/open-apis/bitable/v1/apps/{app_token}/tables/{table_id}/records",
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=utf-8"},
                json={"fields": dict(fields)},
            )
            payload = _checked_feishu_response(response, operation="create Feishu Base record")
        data = payload.get("data")
        record = data.get("record") if isinstance(data, Mapping) else None
        record_id = record.get("record_id") if isinstance(record, Mapping) else None
        if not isinstance(record_id, str) or not record_id.strip():
            raise FeishuBaseRecordConnectorError("Feishu Base create response did not include a record id.")
        return FeishuBaseRecordCreateResult(
            record_id=record_id.strip(),
            request_id=response.headers.get("X-Request-Id") or response.headers.get("X-Tt-Logid"),
        )

    def get_record(self, *, app_token: str, table_id: str, record_id: str) -> FeishuBaseRecordState:
        safe_record_id = _clean_required(record_id, "record id")
        with httpx.Client(base_url=self.base_url, timeout=self.timeout, trust_env=False) as client:
            token = self._tenant_access_token(client=client)
            response = client.get(
                f"/open-apis/bitable/v1/apps/{app_token}/tables/{table_id}/records/{safe_record_id}",
                headers={"Authorization": f"Bearer {token}"},
            )
            payload = _checked_feishu_response(response, operation="fetch Feishu Base record")
        return _record_state_from_payload(payload, fallback_record_id=safe_record_id)

    def update_record(
        self,
        *,
        app_token: str,
        table_id: str,
        record_id: str,
        fields: Mapping[str, object],
    ) -> FeishuBaseRecordState:
        safe_record_id = _clean_required(record_id, "record id")
        with httpx.Client(base_url=self.base_url, timeout=self.timeout, trust_env=False) as client:
            token = self._tenant_access_token(client=client)
            response = client.put(
                f"/open-apis/bitable/v1/apps/{app_token}/tables/{table_id}/records/{safe_record_id}",
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=utf-8"},
                json={"fields": dict(fields)},
            )
            payload = _checked_feishu_response(response, operation="update Feishu Base record")
        return _record_state_from_payload(payload, fallback_record_id=safe_record_id)

    def _tenant_access_token(self, *, client: httpx.Client) -> str:
        response = client.post(
            "/open-apis/auth/v3/tenant_access_token/internal",
            json={"app_id": _required_env("FEISHU_APP_ID"), "app_secret": _required_env("FEISHU_APP_SECRET")},
        )
        payload = _checked_feishu_response(response, operation="fetch Feishu tenant token")
        token = payload.get("tenant_access_token")
        if not isinstance(token, str) or not token.strip():
            raise FeishuBaseRecordConnectorError("Feishu token response did not include a tenant token.")
        return token.strip()


class FeishuBaseRecordConnectorError(Exception):
    """Raised for sanitized Feishu Base connector failures."""


def feishu_base_record_factory(context: ConnectorFactoryContext) -> FeishuBaseRecordConnector:
    return FeishuBaseRecordConnector(project_id=context.project_id, target_binding=context.target_binding)


def _target_config(target_binding: ConnectorTargetBinding) -> _FeishuBaseTargetConfig:
    target_ref = target_binding.target_ref
    return _FeishuBaseTargetConfig(
        base_app_id=_target_ref_str(target_ref, "base_app_id"),
        table_id=_target_ref_str(target_ref, "table_id"),
        title_field=_target_ref_str(target_ref, "title_field", default="Title"),
        status_field=_target_ref_str(target_ref, "status_field", default="Status"),
        proof_id_field=_target_ref_str(target_ref, "proof_id_field", default="Proof ID"),
        summary_field=_target_ref_str(target_ref, "summary_field", default="Summary"),
        open_status=_target_ref_str(target_ref, "open_status", default="open"),
        resolved_status=_target_ref_str(target_ref, "resolved_status", default="resolved"),
    )


def _record_fields(*, request: BusinessActionExecutionRequest, target: _FeishuBaseTargetConfig) -> dict[str, object]:
    title = _metadata_text(request.metadata, "display", "title") or request.description
    summary = _metadata_text(request.metadata, "display", "summary") or request.description
    proof_id = "openhive-" + sha256(request.idempotency_key.encode("utf-8")).hexdigest()[:24]
    return {
        target.title_field: title[:500],
        target.status_field: target.open_status,
        target.proof_id_field: proof_id,
        target.summary_field: summary[:1000],
    }


def _checked_feishu_response(response: httpx.Response, *, operation: str) -> Mapping[str, object]:
    try:
        payload = response.json()
    except ValueError as exc:
        raise FeishuBaseRecordConnectorError(
            f"Could not {operation}: non-JSON response status {response.status_code}."
        ) from exc
    if not isinstance(payload, Mapping):
        raise FeishuBaseRecordConnectorError(
            f"Could not {operation}: malformed response status {response.status_code}."
        )
    code = payload.get("code")
    if response.status_code >= 400 or code not in {0, None}:
        message = payload.get("msg")
        safe_message = message if isinstance(message, str) and message.strip() else "request failed"
        raise FeishuBaseRecordConnectorError(f"Could not {operation}: Feishu returned code {code}: {safe_message}.")
    return cast(Mapping[str, object], payload)


def _record_state_from_payload(payload: Mapping[str, object], *, fallback_record_id: str) -> FeishuBaseRecordState:
    data = payload.get("data")
    record = data.get("record") if isinstance(data, Mapping) else None
    if not isinstance(record, Mapping):
        raise FeishuBaseRecordConnectorError("Feishu Base record response did not include a record object.")
    record_id = record.get("record_id")
    fields = record.get("fields")
    return FeishuBaseRecordState(
        record_id=record_id.strip() if isinstance(record_id, str) and record_id.strip() else fallback_record_id,
        fields=cast(Mapping[str, object], fields if isinstance(fields, Mapping) else {}),
        observed_at=_record_observed_at(record),
    )


def _record_observed_at(record: Mapping[str, object]) -> datetime:
    value = record.get("last_modified_time") or record.get("created_time")
    if isinstance(value, int):
        return datetime.fromtimestamp(value / 1000, tz=UTC)
    if isinstance(value, str) and value.isdigit():
        return datetime.fromtimestamp(int(value) / 1000, tz=UTC)
    return datetime.now(UTC)


def _required_env(key: str) -> str:
    value = os.getenv(key, "").strip()
    if not value:
        raise FeishuBaseRecordConnectorError(f"Missing required Feishu credential env key {key}.")
    return value


def _target_ref_str(target_ref: Mapping[str, object], key: str, *, default: str | None = None) -> str:
    value = target_ref.get(key)
    if isinstance(value, str) and value.strip():
        return value.strip()
    if default is not None:
        return default
    from hive.governance.operational_execution import OperationalExecutionError

    raise OperationalExecutionError(f"Feishu Base target binding requires target_ref.{key}.")


def _clean_required(value: str, label: str) -> str:
    clean = value.strip()
    if not clean:
        raise FeishuBaseRecordConnectorError(f"Feishu Base {label} must be non-empty.")
    return clean


def _required_external_record_id(external_ref: Mapping[str, object]) -> str:
    value = external_ref.get("record_id")
    if isinstance(value, str) and value.strip():
        return value.strip()
    from hive.governance.operational_execution import OperationalExecutionError

    raise OperationalExecutionError("Feishu Base record outcome sync requires external_ref.record_id.")


def _field_text(fields: Mapping[str, object], key: str) -> str | None:
    value = fields.get(key)
    if isinstance(value, str) and value.strip():
        return value.strip()
    if isinstance(value, list) and value:
        text = "".join(str(item.get("text") if isinstance(item, Mapping) else item) for item in value)
        return text.strip() or None
    if value is not None:
        return str(value).strip() or None
    return None


def _normalize_outcome_status(observed_status: str, *, target: _FeishuBaseTargetConfig) -> str:
    clean = observed_status.strip()
    if clean.casefold() == target.resolved_status.casefold():
        return "resolved"
    if clean.casefold() == target.open_status.casefold():
        return "open"
    normalized = "".join(char.lower() if char.isalnum() else "_" for char in clean).strip("_")
    return (normalized or "unknown")[:32]


def _metadata_text(metadata: Mapping[str, object], *path: str) -> str | None:
    current: object = metadata
    for key in path:
        if not isinstance(current, Mapping):
            return None
        current = current.get(key)
    if isinstance(current, str) and current.strip():
        return current.strip()
    return None


def _optional_str(value: object) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None
