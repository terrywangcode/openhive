"""Tests for shared policy decision models."""

from __future__ import annotations

import pytest

from hive.policy import PolicyDecision, PolicyEffect


def test_policy_decision_allow_helpers_cover_explicit_effects() -> None:
    assert PolicyDecision.allow_decision().allow is True
    assert PolicyDecision.allow_with_restrictions(
        reason="restricted",
        restrictions={"network_mode_hint": "allowlisted"},
    ).allow is True
    assert PolicyDecision.allow_with_redaction(
        reason="redacted",
        redactions=("secret",),
    ).allow is True
    assert PolicyDecision.deny(reason="blocked").allow is False
    assert PolicyDecision.require_approval(reason="review").requires_approval is True


def test_policy_decision_requires_effect_specific_payloads() -> None:
    with pytest.raises(ValueError, match="restrictions"):
        PolicyDecision(effect=PolicyEffect.ALLOW_WITH_RESTRICTIONS, reason="missing restrictions")

    with pytest.raises(ValueError, match="redactions"):
        PolicyDecision(effect=PolicyEffect.ALLOW_WITH_REDACTION, reason="missing redactions")
