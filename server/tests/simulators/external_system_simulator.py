"""Reusable stateful external-system simulator primitives for OpenHive tests.

These helpers fake the external system, not OpenHive internals. Connector/E2E
tests should still drive OpenHive through real service calls or HTTP boundaries.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

OutcomeState = Literal[
    "pending",
    "in_progress",
    "resolved_candidate",
    "resolved",
    "escalated",
    "false_positive",
    "ignored",
    "stale",
    "superseded",
    "failed",
    "unknown",
]
TaskStatus = Literal["open", "completed", "canceled"]
FailureMode = Literal[
    "timeout",
    "rate_limit",
    "malformed_json",
    "permission_denied",
    "token_expired",
    "partial_success",
]


class SimulatorError(RuntimeError):
    """Base class for simulated external-system failures."""


class SimulatedTimeoutError(SimulatorError):
    """Raised when the simulator is asked to emulate an upstream timeout."""


class SimulatedRateLimitError(SimulatorError):
    """Raised when the simulator is asked to emulate an upstream 429."""


class SimulatedPermissionDeniedError(SimulatorError):
    """Raised when the simulator is asked to emulate a permission denial."""


class SimulatedMalformedResponseError(SimulatorError):
    """Raised when the simulator is asked to emulate an invalid upstream response."""


@dataclass(frozen=True)
class SimulatedTask:
    external_ref: str
    title: str
    payload: dict[str, object]
    target_binding_id: str
    idempotency_key: str
    status: TaskStatus = "open"
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())


@dataclass(frozen=True)
class SimulatedWebhook:
    event_id: str
    connector_id: str
    external_ref: str
    event_type: str
    payload: dict[str, object]
    signature: str
    observed_at: str


@dataclass(frozen=True)
class OutcomeTarget:
    target_id: str
    external_ref: str
    connector_id: str
    current_state: OutcomeState = "pending"


@dataclass(frozen=True)
class OutcomeEvent:
    event_id: str
    target_id: str
    external_ref: str
    state: OutcomeState
    source: str
    source_ref: str
    observed_at: str


class StatefulExternalSystemSimulator:
    """Minimal stateful simulator for task-style action connectors."""

    def __init__(self, *, connector_id: str, signing_secret: str = "test-secret") -> None:
        self.connector_id = connector_id
        self.signing_secret = signing_secret.encode("utf-8")
        self._task_seq = 0
        self._event_seq = 0
        self.tasks_by_ref: dict[str, SimulatedTask] = {}
        self.tasks_by_idempotency_key: dict[str, str] = {}
        self.webhooks: list[SimulatedWebhook] = []

    def create_task(
        self,
        *,
        title: str,
        payload: dict[str, object],
        target_binding_id: str,
        idempotency_key: str,
        failure: FailureMode | None = None,
    ) -> SimulatedTask:
        self._raise_failure(failure)
        existing_ref = self.tasks_by_idempotency_key.get(idempotency_key)
        if existing_ref is not None:
            return self.tasks_by_ref[existing_ref]
        self._task_seq += 1
        external_ref = f"task_{self._task_seq:03d}"
        task = SimulatedTask(
            external_ref=external_ref,
            title=title,
            payload=dict(payload),
            target_binding_id=target_binding_id,
            idempotency_key=idempotency_key,
        )
        self.tasks_by_ref[external_ref] = task
        self.tasks_by_idempotency_key[idempotency_key] = external_ref
        return task

    def get_status(self, external_ref: str, *, failure: FailureMode | None = None) -> TaskStatus:
        self._raise_failure(failure)
        return self.tasks_by_ref[external_ref].status

    def complete_task(self, external_ref: str, *, actor_ref: str = "external:user") -> SimulatedWebhook:
        task = self._replace_task_status(external_ref, "completed")
        return self._build_task_status_webhook(task=task, status="completed", actor_ref=actor_ref)

    def cancel_task(self, external_ref: str, *, actor_ref: str = "external:user") -> SimulatedWebhook:
        task = self._replace_task_status(external_ref, "canceled")
        return self._build_task_status_webhook(task=task, status="canceled", actor_ref=actor_ref)

    def duplicate_webhook(self, webhook: SimulatedWebhook) -> SimulatedWebhook:
        self.webhooks.append(webhook)
        return webhook

    def verify_signature(self, payload: dict[str, object], signature: str) -> bool:
        return hmac.compare_digest(self.sign_payload(payload), signature)

    def sign_payload(self, payload: dict[str, object]) -> str:
        serialized = json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hmac.new(self.signing_secret, serialized, hashlib.sha256).hexdigest()

    def _build_task_status_webhook(
        self,
        *,
        task: SimulatedTask,
        status: TaskStatus,
        actor_ref: str,
    ) -> SimulatedWebhook:
        self._event_seq += 1
        observed_at = datetime.now(UTC).isoformat()
        payload: dict[str, object] = {
            "event_id": f"evt_{self._event_seq:03d}",
            "task_id": task.external_ref,
            "status": status,
            "actor_ref": actor_ref,
            "observed_at": observed_at,
        }
        webhook = SimulatedWebhook(
            event_id=str(payload["event_id"]),
            connector_id=self.connector_id,
            external_ref=task.external_ref,
            event_type="task_status_changed",
            payload=payload,
            signature=self.sign_payload(payload),
            observed_at=observed_at,
        )
        self.webhooks.append(webhook)
        return webhook

    def _replace_task_status(self, external_ref: str, status: TaskStatus) -> SimulatedTask:
        current = self.tasks_by_ref[external_ref]
        updated = SimulatedTask(
            external_ref=current.external_ref,
            title=current.title,
            payload=current.payload,
            target_binding_id=current.target_binding_id,
            idempotency_key=current.idempotency_key,
            status=status,
            created_at=current.created_at,
            updated_at=datetime.now(UTC).isoformat(),
        )
        self.tasks_by_ref[external_ref] = updated
        return updated

    def _raise_failure(self, failure: FailureMode | None) -> None:
        if failure == "timeout":
            raise SimulatedTimeoutError("simulated upstream timeout")
        if failure == "rate_limit":
            raise SimulatedRateLimitError("simulated upstream rate limit")
        if failure == "permission_denied":
            raise SimulatedPermissionDeniedError("simulated upstream permission denial")
        if failure in {"malformed_json", "token_expired", "partial_success"}:
            raise SimulatedMalformedResponseError(f"simulated upstream {failure}")


class OutcomeHarness:
    """Small in-memory outcome tracker for simulator E2E tests."""

    def __init__(self) -> None:
        self.targets_by_external_ref: dict[str, OutcomeTarget] = {}
        self.events_by_event_id: dict[str, OutcomeEvent] = {}
        self.orphan_webhooks: list[SimulatedWebhook] = []

    def create_target(self, *, target_id: str, connector_id: str, external_ref: str) -> OutcomeTarget:
        target = OutcomeTarget(target_id=target_id, connector_id=connector_id, external_ref=external_ref)
        self.targets_by_external_ref[external_ref] = target
        self.reconcile_orphans()
        return target

    def apply_webhook(self, webhook: SimulatedWebhook) -> OutcomeEvent | None:
        if webhook.event_id in self.events_by_event_id:
            return None
        target = self.targets_by_external_ref.get(webhook.external_ref)
        if target is None:
            self.orphan_webhooks.append(webhook)
            return None
        state = _state_from_external_status(str(webhook.payload.get("status", "unknown")))
        updated = OutcomeTarget(
            target_id=target.target_id,
            external_ref=target.external_ref,
            connector_id=target.connector_id,
            current_state=state,
        )
        self.targets_by_external_ref[webhook.external_ref] = updated
        event = OutcomeEvent(
            event_id=webhook.event_id,
            target_id=target.target_id,
            external_ref=webhook.external_ref,
            state=state,
            source=webhook.connector_id,
            source_ref=webhook.external_ref,
            observed_at=webhook.observed_at,
        )
        self.events_by_event_id[webhook.event_id] = event
        return event

    def apply_poll_status(self, *, connector_id: str, external_ref: str, status: TaskStatus) -> OutcomeEvent | None:
        event_id = f"poll:{connector_id}:{external_ref}:{status}"
        webhook = SimulatedWebhook(
            event_id=event_id,
            connector_id=connector_id,
            external_ref=external_ref,
            event_type="task_status_polled",
            payload={"event_id": event_id, "task_id": external_ref, "status": status},
            signature="poll",
            observed_at=datetime.now(UTC).isoformat(),
        )
        return self.apply_webhook(webhook)

    def reconcile_orphans(self) -> None:
        remaining: list[SimulatedWebhook] = []
        for webhook in self.orphan_webhooks:
            if self.apply_webhook(webhook) is None:
                remaining.append(webhook)
        self.orphan_webhooks = remaining

    def write_raw_payload(self, *, runtime_root: Path, project_id: str, webhook: SimulatedWebhook) -> Path:
        output_dir = runtime_root / "projects" / project_id / "outcome" / "raw"
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / f"{webhook.event_id}.json"
        output_path.write_text(json.dumps(webhook.payload, ensure_ascii=True, sort_keys=True), encoding="utf-8")
        return output_path


def _state_from_external_status(status: str) -> OutcomeState:
    if status == "completed":
        return "resolved_candidate"
    if status == "canceled":
        return "failed"
    if status == "open":
        return "in_progress"
    return "unknown"
