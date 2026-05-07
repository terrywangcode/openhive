"""Tests for project-level operational action settings helpers."""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from hive.connectors.composition import build_default_connector_registry
from hive.connectors.models import ConnectorTargetBinding
from hive.gateway.api.projects import (
    ProjectOperationalActionSettingsUpdateRequest,
    _build_operational_action_settings_response,
    _enforce_operational_action_review_policy,
    _serialize_operational_action_settings_update,
)
from hive.governance.operational_policy import approval_policy_from_project_config


def test_operational_action_settings_resolve_enabled_packs_and_boundary_notes() -> None:
    response = _build_operational_action_settings_response(
        {
            "operational_actions": {
                "packs": {
                    "customer_signal_triage": {"enabled": True},
                    "policy_monitor": {"enabled": False},
                },
                "approval_policy": {"approval_required": True, "required_role": "admin"},
            }
        }
    )

    enabled = {pack.pack_id for pack in response.packs if pack.enabled}
    pack_counts = {pack.pack_id: pack.rule_count for pack in response.packs}
    assert enabled == {"customer_signal_triage"}
    assert {pack.pack_id for pack in response.packs if pack.installed} == set()
    assert pack_counts["customer_signal_triage"] > 0
    assert pack_counts["market_intelligence"] > 0
    assert response.policy.required_role == "admin"
    assert response.policy.connector_mode == "local_record_only"
    assert response.policy.external_writeback_enabled is False
    assert any("no external CRM" in note for note in response.boundary_notes)


def test_operational_action_settings_resolve_target_binding_mode() -> None:
    response = _build_operational_action_settings_response(
        {
            "operational_actions": {
                "packs": {"intelligence_briefing": {"enabled": True}},
                "approval_policy": {"approval_required": True, "required_role": "pm"},
                "connector_mode": "target_binding",
                "external_writeback_enabled": True,
            }
        }
    )

    assert response.policy.connector_mode == "target_binding"
    assert response.policy.external_writeback_enabled is True
    assert any("project-scoped connector target bindings" in note for note in response.boundary_notes)
    assert any("fixture/sandbox/tenant proof level" in note for note in response.boundary_notes)


def test_operational_action_settings_reflect_enabled_fixture_target_bindings() -> None:
    response = _build_operational_action_settings_response(
        {
            "operational_actions": {
                "packs": {"intelligence_briefing": {"enabled": True}},
                "approval_policy": {"approval_required": True, "required_role": "pm"},
            }
        },
        target_bindings=[
            _target_binding(
                connector_id="fixture.external_action",
                capability_id="fixture.action.create",
                allowed_actions=["fixture.action.create"],
            )
        ],
        registry=build_default_connector_registry(),
    )

    assert response.policy.connector_mode == "target_binding"
    assert response.policy.external_writeback_enabled is True
    assert any("fixture_external" in note for note in response.boundary_notes)
    assert any("does not prove customer-visible external writeback" in note for note in response.boundary_notes)


def test_operational_action_settings_prefers_project_pack_installations() -> None:
    response = _build_operational_action_settings_response(
        {
            "operational_actions": {
                "packs": {"customer_signal_triage": {"enabled": True}},
                "approval_policy": {"approval_required": True, "required_role": "pm"},
            }
        },
        pack_installations=[
            {
                "id": "op_pack_1",
                "pack_id": "policy_monitor",
                "display_name": "Policy Monitor",
                "version": "1.0.0",
                "source": "builtin",
                "enabled": True,
            },
            {
                "id": "op_pack_2",
                "pack_id": "customer_signal_triage",
                "display_name": "Customer Signal Triage",
                "version": "1.0.0",
                "source": "builtin",
                "enabled": False,
            },
        ],
    )

    enabled = {pack.pack_id for pack in response.packs if pack.enabled}
    installed = {pack.pack_id for pack in response.packs if pack.installed}
    assert enabled == {"policy_monitor"}
    assert installed == {"policy_monitor", "customer_signal_triage"}


def test_operational_action_settings_ignores_disabled_or_local_target_bindings() -> None:
    response = _build_operational_action_settings_response(
        {
            "operational_actions": {
                "packs": {"intelligence_briefing": {"enabled": True}},
                "approval_policy": {"approval_required": True, "required_role": "pm"},
            }
        },
        target_bindings=[
            _target_binding(
                connector_id="fixture.external_action",
                capability_id="fixture.action.create",
                allowed_actions=["fixture.action.create"],
                enabled=False,
            ),
            _target_binding(
                connector_id="local_record",
                capability_id="local_record.action",
                allowed_actions=["record_approved_action"],
            ),
        ],
        registry=build_default_connector_registry(),
    )

    assert response.policy.connector_mode == "local_record_only"
    assert response.policy.external_writeback_enabled is False
    assert any("no external CRM" in note for note in response.boundary_notes)


def test_operational_action_settings_update_rejects_unknown_pack() -> None:
    request = ProjectOperationalActionSettingsUpdateRequest(
        enabled_pack_ids=["unknown_pack"],
        approval_required=True,
        required_role="pm",
    )

    with pytest.raises(HTTPException, match="Unknown operational action pack"):
        _serialize_operational_action_settings_update(request)


def test_operational_action_settings_update_preserves_existing_connector_mode() -> None:
    request = ProjectOperationalActionSettingsUpdateRequest(
        enabled_pack_ids=["intelligence_briefing"],
        approval_required=True,
        required_role="admin",
    )

    payload = _serialize_operational_action_settings_update(
        request,
        existing_config={
            "operational_actions": {
                "connector_mode": "target_binding",
                "external_writeback_enabled": True,
            }
        },
    )

    assert payload["connector_mode"] == "target_binding"
    assert payload["external_writeback_enabled"] is True


def test_operational_action_settings_update_forces_local_record_mode_safe() -> None:
    request = ProjectOperationalActionSettingsUpdateRequest(
        enabled_pack_ids=["intelligence_briefing"],
        approval_required=True,
        required_role="admin",
        connector_mode="local_record_only",
        external_writeback_enabled=True,
    )

    payload = _serialize_operational_action_settings_update(request)

    assert payload["connector_mode"] == "local_record_only"
    assert payload["external_writeback_enabled"] is False


def test_operational_action_settings_resolve_project_policy_for_materialization() -> None:
    policy = approval_policy_from_project_config(
        {
            "operational_actions": {
                "approval_policy": {"approval_required": True, "required_role": "admin"},
            }
        }
    )

    assert policy.approval_required is True
    assert policy.required_role == "admin"


def test_operational_action_review_policy_blocks_pm_when_admin_required() -> None:
    with pytest.raises(HTTPException, match="requires admin role"):
        _enforce_operational_action_review_policy(
            project_config={
                "operational_actions": {
                    "approval_policy": {"approval_required": True, "required_role": "admin"},
                }
            },
            current_user={"role": "pm"},
        )


def test_operational_action_review_policy_allows_admin_for_pm_required() -> None:
    _enforce_operational_action_review_policy(
        project_config={
            "operational_actions": {
                "approval_policy": {"approval_required": True, "required_role": "pm"},
            }
        },
        current_user={"role": "admin"},
    )


def _target_binding(
    *,
    connector_id: str,
    capability_id: str,
    allowed_actions: list[str],
    enabled: bool = True,
) -> ConnectorTargetBinding:
    return ConnectorTargetBinding(
        binding_id=f"{connector_id}.binding",
        project_id="proj-1",
        connector_id=connector_id,
        capability_id=capability_id,
        target_type="fixture",
        target_ref={"ref": "safe-fixture"},
        display_name="Fixture binding",
        allowed_actions=allowed_actions,
        approval_policy_ref=None,
        credential_ref="credential-handle://project/proj-1/connector/fixture/test-handle",
        enabled=enabled,
    )
