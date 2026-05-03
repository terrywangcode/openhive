"""Generic approval policy models for operational actions."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ApprovalPolicy(BaseModel):
    """Scenario-agnostic approval policy stored with operational proposals."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    approval_required: bool = True
    auto_apply_allowed: bool = False
    required_role: str | None = "pm"
    min_severity_requires_approval: Literal["low", "medium", "high"] | None = "medium"
    external_write_requires_approval: bool = True
    dual_control_required: bool = False


class ApprovalPolicyDecision(BaseModel):
    """Deterministic approval decision and operator-facing explanation."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    approval_required: bool
    auto_apply_allowed: bool
    required_role: str | None = None
    blockers: list[str] = Field(default_factory=list)
    explanation: str


_SEVERITY_ORDER = {"low": 0, "medium": 1, "high": 2}


def evaluate_approval_policy(
    *,
    policy: ApprovalPolicy,
    severity: str,
    connector_supports_external_write: bool,
) -> ApprovalPolicyDecision:
    """Evaluate approval policy without any model or gateway dependency."""
    blockers: list[str] = []
    approval_required = policy.approval_required
    severity_rank = _SEVERITY_ORDER.get(severity, _SEVERITY_ORDER["medium"])
    min_severity = policy.min_severity_requires_approval
    if min_severity is not None and severity_rank >= _SEVERITY_ORDER[min_severity]:
        approval_required = True
        blockers.append(f"{severity} severity requires approval")
    if connector_supports_external_write and policy.external_write_requires_approval:
        approval_required = True
        blockers.append("external write connectors require approval")
    if policy.dual_control_required:
        approval_required = True
        blockers.append("dual control is required")

    auto_apply_allowed = policy.auto_apply_allowed and not approval_required
    if approval_required:
        explanation = "Operator approval is required before this action can execute."
    elif auto_apply_allowed:
        explanation = "Policy allows automatic execution for this action."
    else:
        explanation = "Automatic execution is disabled by policy."

    return ApprovalPolicyDecision(
        approval_required=approval_required,
        auto_apply_allowed=auto_apply_allowed,
        required_role=policy.required_role if approval_required else None,
        blockers=blockers,
        explanation=explanation,
    )


def approval_policy_from_project_config(project_config: Mapping[str, object]) -> ApprovalPolicy:
    """Resolve the generic operational-action approval policy from project config."""
    operational_actions = project_config.get("operational_actions")
    operational_config = operational_actions if isinstance(operational_actions, Mapping) else {}
    approval_policy = operational_config.get("approval_policy")
    policy_config = approval_policy if isinstance(approval_policy, Mapping) else {}
    required_role = policy_config.get("required_role")
    return ApprovalPolicy(
        approval_required=bool(policy_config.get("approval_required", True)),
        required_role=required_role if required_role in {"pm", "admin"} else "pm",
    )
