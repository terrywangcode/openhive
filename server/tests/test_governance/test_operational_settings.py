"""Tests for project-level operational action settings helpers."""

from __future__ import annotations

import pytest
from fastapi import HTTPException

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
    assert pack_counts["customer_signal_triage"] > 0
    assert pack_counts["market_intelligence"] > 0
    assert response.policy.required_role == "admin"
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
