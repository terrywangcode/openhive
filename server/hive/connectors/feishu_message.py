"""Feishu message publish connector for governed external writeback."""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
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

FEISHU_MESSAGE_CONNECTOR_ID = "feishu.message.publish"
FEISHU_MESSAGE_CAPABILITY_ID = "feishu.message.send"
FEISHU_MESSAGE_ALLOWED_ACTION = "publish_artifact"
FEISHU_MESSAGE_CREDENTIAL_HANDLE = "credential-handle://env/feishu/default"

FEISHU_MESSAGE_DESCRIPTOR = ConnectorDescriptor(
    connector_id=FEISHU_MESSAGE_CONNECTOR_ID,
    connector_type="publish",
    display_name="Feishu message publish",
    capabilities=[FEISHU_MESSAGE_CAPABILITY_ID],
    supports_dry_run=True,
    supports_idempotency=True,
    supports_status_sync=True,
    external_write=True,
    credential_classes=["feishu.channel"],
)


class FeishuMessageSendResult(Protocol):
    """Safe result returned by a Feishu message sender."""

    message_id: str
    request_id: str | None


class FeishuMessageStateResult(Protocol):
    """Safe status fields returned by Feishu message lookup."""

    message_id: str
    chat_id: str | None
    status: str
    summary: str
    observed_at: datetime
    deleted: bool
    updated: bool
    msg_type: str | None


class FeishuMessageSender(Protocol):
    """Minimal external boundary for sending and checking one approved Feishu message."""

    def send_text_message(self, *, chat_id: str, text: str, idempotency_key: str) -> FeishuMessageSendResult: ...

    def get_message_state(self, *, message_id: str) -> FeishuMessageStateResult: ...


class _DefaultFeishuMessageSendResult:
    def __init__(self, *, message_id: str, request_id: str | None) -> None:
        self.message_id = message_id
        self.request_id = request_id


class _DefaultFeishuMessageStateResult:
    def __init__(
        self,
        *,
        message_id: str,
        chat_id: str | None,
        status: str,
        summary: str,
        observed_at: datetime,
        deleted: bool,
        updated: bool,
        msg_type: str | None,
    ) -> None:
        self.message_id = message_id
        self.chat_id = chat_id
        self.status = status
        self.summary = summary
        self.observed_at = observed_at
        self.deleted = deleted
        self.updated = updated
        self.msg_type = msg_type


class FeishuMessageConnector:
    """Publish reviewed operational artifacts to an explicitly bound Feishu chat."""

    connector_id = FEISHU_MESSAGE_CONNECTOR_ID
    supports_external_write = True

    def __init__(
        self,
        *,
        project_id: str,
        target_binding: ConnectorTargetBinding,
        sender: FeishuMessageSender | None = None,
    ) -> None:
        self.project_id = project_id
        self.target_binding = target_binding
        self.sender = sender or EnvFeishuMessageSender()

    def dry_run(self, request: BusinessActionExecutionRequest) -> BusinessActionDryRunResult:
        self._validate_request(request)
        text = _render_message_text(request)
        return BusinessActionDryRunResult(
            connector_id=self.connector_id,
            would_execute=True,
            summary="Would send a reviewed artifact notification to the bound Feishu chat after approval.",
            redacted_payload_preview={
                "target_binding_id": self.target_binding.binding_id,
                "target_type": self.target_binding.target_type,
                "action_type": request.action_type,
                "chat_id": _chat_id(self.target_binding),
                "message_chars": len(text),
                "artifact_kind": _optional_str(request.payload.get("artifact_kind")),
            },
            risk_notes=[
                "real Feishu writeback",
                "requires approval, idempotency key, scoped target binding, and gateway-held credential handle",
            ],
        )

    def execute(self, request: BusinessActionExecutionRequest) -> BusinessActionExecutionResult:
        self._validate_request(request)
        chat_id = _chat_id(self.target_binding)
        text = _render_message_text(request)
        sent = self.sender.send_text_message(
            chat_id=chat_id,
            text=text,
            idempotency_key=request.idempotency_key,
        )
        return BusinessActionExecutionResult(
            status="succeeded",
            summary="Feishu message sent to the bound chat.",
            external_ref={"system": self.connector_id, "message_id": sent.message_id, "chat_id": chat_id},
            affected_paths=[],
            redacted_result={
                "target_binding_id": self.target_binding.binding_id,
                "target_type": self.target_binding.target_type,
                "message_id": sent.message_id,
                "request_id": sent.request_id,
                "artifact_kind": _optional_str(request.payload.get("artifact_kind")),
            },
        )

    def sync_outcome(self, request: ConnectorOutcomeSyncRequest) -> ConnectorOutcomeSyncResult:
        self._validate_sync_request(request)
        external_ref = request.external_ref or {}
        message_id = _required_external_message_id(external_ref)
        state = self.sender.get_message_state(message_id=message_id)
        chat_id = _chat_id(self.target_binding)
        if state.chat_id is not None and state.chat_id != chat_id:
            from hive.governance.operational_execution import OperationalExecutionError

            raise OperationalExecutionError("Feishu message outcome sync returned a different chat binding.")
        return ConnectorOutcomeSyncResult(
            status=state.status,
            summary=state.summary,
            external_ref={"system": self.connector_id, "message_id": state.message_id, "chat_id": chat_id},
            observed_at=state.observed_at,
            metadata={
                "target_binding_id": self.target_binding.binding_id,
                "target_type": self.target_binding.target_type,
                "message_id": state.message_id,
                "message_exists": True,
                "deleted": state.deleted,
                "updated": state.updated,
                "msg_type": state.msg_type,
                "outcome_claim": "message_existence",
            },
        )

    def _validate_request(self, request: BusinessActionExecutionRequest) -> None:
        from hive.governance.operational_execution import OperationalExecutionError

        if self.target_binding.project_id != self.project_id or request.project_id != self.project_id:
            raise OperationalExecutionError("Connector target binding project does not match execution project.")
        if self.target_binding.connector_id != self.connector_id or request.connector_id != self.connector_id:
            raise OperationalExecutionError("Connector target binding does not match connector.")
        if self.target_binding.capability_id != FEISHU_MESSAGE_CAPABILITY_ID:
            raise OperationalExecutionError("Connector target binding capability is not allowed for Feishu messages.")
        if not self.target_binding.enabled:
            raise OperationalExecutionError("Connector target binding is disabled.")
        if request.target_binding_id != self.target_binding.binding_id:
            raise OperationalExecutionError("Execution request target binding does not match connector binding.")
        if FEISHU_MESSAGE_ALLOWED_ACTION not in self.target_binding.allowed_actions:
            raise OperationalExecutionError("Connector target binding does not allow Feishu message publication.")
        if request.credential_handle != self.target_binding.credential_ref or request.credential_handle is None:
            raise OperationalExecutionError("Feishu message connector requires an opaque credential handle.")
        if not request.idempotency_key:
            raise OperationalExecutionError("Feishu message connector requires an idempotency key.")
        _chat_id(self.target_binding)

    def _validate_sync_request(self, request: ConnectorOutcomeSyncRequest) -> None:
        from hive.governance.operational_execution import OperationalExecutionError

        if self.target_binding.project_id != self.project_id or request.project_id != self.project_id:
            raise OperationalExecutionError("Connector target binding project does not match outcome sync project.")
        if self.target_binding.connector_id != self.connector_id or request.connector_id != self.connector_id:
            raise OperationalExecutionError("Connector target binding does not match outcome sync connector.")
        if self.target_binding.capability_id != FEISHU_MESSAGE_CAPABILITY_ID:
            raise OperationalExecutionError("Connector target binding capability is not allowed for Feishu messages.")
        if not self.target_binding.enabled:
            raise OperationalExecutionError("Connector target binding is disabled.")
        if request.target_binding_id != self.target_binding.binding_id:
            raise OperationalExecutionError("Outcome sync target binding does not match connector binding.")
        if request.credential_handle != self.target_binding.credential_ref or request.credential_handle is None:
            raise OperationalExecutionError("Feishu message outcome sync requires an opaque credential handle.")
        _chat_id(self.target_binding)


class EnvFeishuMessageSender:
    """Send Feishu text messages using secrets held in gateway process environment."""

    def __init__(self, *, base_url: str = "https://open.feishu.cn", timeout: float = 15.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def send_text_message(self, *, chat_id: str, text: str, idempotency_key: str) -> FeishuMessageSendResult:
        app_id = _required_env("FEISHU_APP_ID")
        app_secret = _required_env("FEISHU_APP_SECRET")
        with httpx.Client(base_url=self.base_url, timeout=self.timeout, trust_env=False) as client:
            token = self._tenant_access_token(client=client, app_id=app_id, app_secret=app_secret)
            response = client.post(
                "/open-apis/im/v1/messages",
                params={"receive_id_type": "chat_id"},
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json; charset=utf-8",
                    "X-Request-Id": _safe_request_id(idempotency_key),
                },
                json={
                    "receive_id": chat_id,
                    "msg_type": "text",
                    "content": json.dumps({"text": text}, ensure_ascii=False),
                },
            )
            payload = _checked_feishu_response(response, operation="send Feishu message")
        data = payload.get("data")
        message_id = ""
        if isinstance(data, Mapping):
            raw_message_id = data.get("message_id")
            if isinstance(raw_message_id, str):
                message_id = raw_message_id.strip()
        if not message_id:
            raise FeishuMessageConnectorError("Feishu send response did not include a message id.")
        return _DefaultFeishuMessageSendResult(
            message_id=message_id,
            request_id=response.headers.get("X-Request-Id") or response.headers.get("X-Tt-Logid"),
        )

    def get_message_state(self, *, message_id: str) -> FeishuMessageStateResult:
        safe_message_id = message_id.strip()
        if not safe_message_id:
            raise FeishuMessageConnectorError("Feishu outcome sync requires an external message id.")
        app_id = _required_env("FEISHU_APP_ID")
        app_secret = _required_env("FEISHU_APP_SECRET")
        with httpx.Client(base_url=self.base_url, timeout=self.timeout, trust_env=False) as client:
            token = self._tenant_access_token(client=client, app_id=app_id, app_secret=app_secret)
            response = client.get(
                f"/open-apis/im/v1/messages/{safe_message_id}",
                headers={"Authorization": f"Bearer {token}"},
            )
            payload = _checked_feishu_response(response, operation="fetch Feishu message state")
        item = _message_item(payload, message_id=safe_message_id)
        deleted = bool(item.get("deleted"))
        updated = bool(item.get("updated"))
        status = "deleted" if deleted else "message_exists"
        summary = "Feishu message was deleted." if deleted else "Feishu message exists in the bound chat."
        return _DefaultFeishuMessageStateResult(
            message_id=_required_item_str(item, "message_id"),
            chat_id=_optional_item_str(item, "chat_id"),
            status=status,
            summary=summary,
            observed_at=_feishu_message_observed_at(item),
            deleted=deleted,
            updated=updated,
            msg_type=_optional_item_str(item, "msg_type"),
        )

    def _tenant_access_token(self, *, client: httpx.Client, app_id: str, app_secret: str) -> str:
        response = client.post(
            "/open-apis/auth/v3/tenant_access_token/internal",
            json={"app_id": app_id, "app_secret": app_secret},
        )
        payload = _checked_feishu_response(response, operation="fetch Feishu tenant token")
        token = payload.get("tenant_access_token")
        if not isinstance(token, str) or not token.strip():
            raise FeishuMessageConnectorError("Feishu token response did not include a tenant token.")
        return token


class FeishuMessageConnectorError(Exception):
    """Raised for sanitized Feishu connector failures."""


def feishu_message_factory(context: ConnectorFactoryContext) -> FeishuMessageConnector:
    return FeishuMessageConnector(project_id=context.project_id, target_binding=context.target_binding)


def _checked_feishu_response(response: httpx.Response, *, operation: str) -> Mapping[str, object]:
    try:
        payload = response.json()
    except ValueError as exc:
        raise FeishuMessageConnectorError(
            f"Could not {operation}: non-JSON response status {response.status_code}."
        ) from exc
    if not isinstance(payload, Mapping):
        raise FeishuMessageConnectorError(f"Could not {operation}: malformed response status {response.status_code}.")
    code = payload.get("code")
    if response.status_code >= 400 or code not in {0, None}:
        message = payload.get("msg")
        safe_message = message if isinstance(message, str) and message.strip() else "request failed"
        raise FeishuMessageConnectorError(f"Could not {operation}: Feishu returned code {code}: {safe_message}.")
    return cast(Mapping[str, object], payload)


def _required_env(key: str) -> str:
    value = os.getenv(key, "").strip()
    if not value:
        raise FeishuMessageConnectorError(f"Missing required Feishu credential env key {key}.")
    return value


def _chat_id(target_binding: ConnectorTargetBinding) -> str:
    value = target_binding.target_ref.get("chat_id")
    if not isinstance(value, str) or not value.strip():
        from hive.governance.operational_execution import OperationalExecutionError

        raise OperationalExecutionError("Feishu message target binding requires target_ref.chat_id.")
    return value.strip()


def _required_external_message_id(external_ref: Mapping[str, object]) -> str:
    value = external_ref.get("message_id")
    if isinstance(value, str) and value.strip():
        return value.strip()
    from hive.governance.operational_execution import OperationalExecutionError

    raise OperationalExecutionError("Feishu message outcome sync requires external_ref.message_id.")


def _message_item(payload: Mapping[str, object], *, message_id: str) -> Mapping[str, object]:
    data = payload.get("data")
    if not isinstance(data, Mapping):
        raise FeishuMessageConnectorError("Feishu message state response did not include data.")
    items = data.get("items")
    if not isinstance(items, list) or not items:
        raise FeishuMessageConnectorError("Feishu message state response did not include a message item.")
    for item in items:
        if not isinstance(item, Mapping):
            continue
        raw_message_id = item.get("message_id")
        if raw_message_id == message_id:
            return cast(Mapping[str, object], item)
    first = items[0]
    if isinstance(first, Mapping):
        return cast(Mapping[str, object], first)
    raise FeishuMessageConnectorError("Feishu message state response included a malformed message item.")


def _required_item_str(item: Mapping[str, object], key: str) -> str:
    value = item.get(key)
    if isinstance(value, str) and value.strip():
        return value.strip()
    raise FeishuMessageConnectorError(f"Feishu message state response did not include {key}.")


def _optional_item_str(item: Mapping[str, object], key: str) -> str | None:
    value = item.get(key)
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _feishu_message_observed_at(item: Mapping[str, object]) -> datetime:
    value = _optional_item_str(item, "update_time") or _optional_item_str(item, "create_time")
    if value is None:
        return datetime.now(UTC)
    try:
        timestamp_ms = int(value)
    except ValueError:
        return datetime.now(UTC)
    return datetime.fromtimestamp(timestamp_ms / 1000, tz=UTC)


def _render_message_text(request: BusinessActionExecutionRequest) -> str:
    artifact_kind = _optional_str(request.payload.get("artifact_kind")) or "artifact"
    title = _metadata_text(request.metadata, "display", "title") or request.description
    summary = _metadata_text(request.metadata, "display", "summary") or request.description
    text = (
        "OpenHive governed publication approved\n"
        f"Project: {request.project_id}\n"
        f"Proposal: {request.proposal_id}\n"
        f"Artifact kind: {artifact_kind}\n"
        f"Title: {title}\n"
        f"Summary: {summary}"
    )
    return text[:1800]


def _metadata_text(metadata: Mapping[str, object], *path: str) -> str | None:
    current: object = metadata
    for key in path:
        if not isinstance(current, Mapping):
            return None
        current = current.get(key)
    if isinstance(current, str) and current.strip():
        return current.strip()
    return None


def _safe_request_id(idempotency_key: str) -> str:
    return "openhive-" + sha256(idempotency_key.encode("utf-8")).hexdigest()[:24]


def _optional_str(value: object) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None
