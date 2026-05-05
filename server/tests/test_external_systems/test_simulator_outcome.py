"""Tests for reusable external-system simulator primitives."""

from __future__ import annotations

from tests.simulators.external_system_simulator import (
    OutcomeHarness,
    SimulatedRateLimitError,
    SimulatedTimeoutError,
)
from tests.simulators.feishu_simulator import build_feishu_simulator


def test_simulator_create_task_is_idempotent_by_key() -> None:
    simulator = build_feishu_simulator()

    first = simulator.create_task(
        title="Follow up with customer",
        payload={"owner_role": "CSM"},
        target_binding_id="binding_001",
        idempotency_key="change_123:task:v1",
    )
    second = simulator.create_task(
        title="Follow up with customer again",
        payload={"owner_role": "CSM"},
        target_binding_id="binding_001",
        idempotency_key="change_123:task:v1",
    )

    assert first.external_ref == second.external_ref
    assert len(simulator.tasks_by_ref) == 1


def test_outcome_harness_deduplicates_duplicate_webhooks() -> None:
    simulator = build_feishu_simulator()
    outcome = OutcomeHarness()
    task = simulator.create_task(
        title="Follow up with customer",
        payload={"owner_role": "CSM"},
        target_binding_id="binding_001",
        idempotency_key="change_124:task:v1",
    )
    outcome.create_target(target_id="change_124", connector_id="feishu.task", external_ref=task.external_ref)
    webhook = simulator.complete_task(task.external_ref)

    first_event = outcome.apply_webhook(webhook)
    duplicate_event = outcome.apply_webhook(webhook)

    assert first_event is not None
    assert first_event.state == "resolved_candidate"
    assert duplicate_event is None
    assert len(outcome.events_by_event_id) == 1
    assert outcome.targets_by_external_ref[task.external_ref].current_state == "resolved_candidate"


def test_outcome_harness_reconciles_webhook_that_arrives_before_target() -> None:
    simulator = build_feishu_simulator()
    outcome = OutcomeHarness()
    task = simulator.create_task(
        title="Follow up with customer",
        payload={"owner_role": "CSM"},
        target_binding_id="binding_001",
        idempotency_key="change_125:task:v1",
    )
    webhook = simulator.complete_task(task.external_ref)

    assert outcome.apply_webhook(webhook) is None
    assert len(outcome.orphan_webhooks) == 1

    outcome.create_target(target_id="change_125", connector_id="feishu.task", external_ref=task.external_ref)

    assert len(outcome.orphan_webhooks) == 0
    assert len(outcome.events_by_event_id) == 1
    assert outcome.targets_by_external_ref[task.external_ref].current_state == "resolved_candidate"


def test_outcome_harness_handles_polling_and_webhook_race_once() -> None:
    simulator = build_feishu_simulator()
    outcome = OutcomeHarness()
    task = simulator.create_task(
        title="Follow up with customer",
        payload={"owner_role": "CSM"},
        target_binding_id="binding_001",
        idempotency_key="change_126:task:v1",
    )
    outcome.create_target(target_id="change_126", connector_id="feishu.task", external_ref=task.external_ref)
    simulator.complete_task(task.external_ref)

    poll_event = outcome.apply_poll_status(
        connector_id="feishu.task",
        external_ref=task.external_ref,
        status=simulator.get_status(task.external_ref),
    )
    duplicate_poll_event = outcome.apply_poll_status(
        connector_id="feishu.task",
        external_ref=task.external_ref,
        status=simulator.get_status(task.external_ref),
    )

    assert poll_event is not None
    assert duplicate_poll_event is None
    assert len(outcome.events_by_event_id) == 1


def test_simulator_verifies_signed_webhook_payloads() -> None:
    simulator = build_feishu_simulator(signing_secret="known-secret")
    task = simulator.create_task(
        title="Follow up with customer",
        payload={"owner_role": "CSM"},
        target_binding_id="binding_001",
        idempotency_key="change_127:task:v1",
    )
    webhook = simulator.complete_task(task.external_ref)

    assert simulator.verify_signature(webhook.payload, webhook.signature) is True
    assert simulator.verify_signature(webhook.payload, "bad-signature") is False


def test_simulator_failure_injection_raises_named_errors() -> None:
    simulator = build_feishu_simulator()

    try:
        simulator.create_task(
            title="Follow up with customer",
            payload={},
            target_binding_id="binding_001",
            idempotency_key="change_128:task:v1",
            failure="timeout",
        )
    except SimulatedTimeoutError as exc:
        assert "timeout" in str(exc)
    else:
        raise AssertionError("expected simulated timeout")

    task = simulator.create_task(
        title="Follow up with customer",
        payload={},
        target_binding_id="binding_001",
        idempotency_key="change_129:task:v1",
    )
    try:
        simulator.get_status(task.external_ref, failure="rate_limit")
    except SimulatedRateLimitError as exc:
        assert "rate limit" in str(exc)
    else:
        raise AssertionError("expected simulated rate limit")
