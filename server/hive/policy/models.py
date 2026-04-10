"""Shared policy decision models for capability and extension governance."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class PolicyEffect(StrEnum):
    """Explicit policy outcomes used across allow, deny, and review flows."""

    ALLOW = "allow"
    DENY = "deny"
    REQUIRE_APPROVAL = "require_approval"
    ALLOW_WITH_RESTRICTIONS = "allow_with_restrictions"
    ALLOW_WITH_REDACTION = "allow_with_redaction"


class PolicyDecision(BaseModel):
    """Structured policy outcome with compatibility helpers for legacy callers."""

    model_config = ConfigDict(frozen=True)

    effect: PolicyEffect
    reason: str = ""
    capability_id: str | None = Field(default=None, min_length=3, max_length=120)
    execution_profile_id: str | None = Field(default=None, min_length=3, max_length=120)
    redactions: tuple[str, ...] = Field(default_factory=tuple)
    restrictions: dict[str, object] = Field(default_factory=dict)
    rule_id: str = Field(default="allow.default", min_length=1, max_length=120)

    @model_validator(mode="after")
    def validate_effect_payload(self) -> PolicyDecision:
        if self.effect == PolicyEffect.ALLOW_WITH_RESTRICTIONS and not self.restrictions:
            raise ValueError("allow_with_restrictions decisions must include restrictions.")
        if self.effect == PolicyEffect.ALLOW_WITH_REDACTION and not self.redactions:
            raise ValueError("allow_with_redaction decisions must include redactions.")
        return self

    @property
    def allow(self) -> bool:
        """Backward-compatible allow flag for older policy consumers."""
        return self.effect in {
            PolicyEffect.ALLOW,
            PolicyEffect.ALLOW_WITH_RESTRICTIONS,
            PolicyEffect.ALLOW_WITH_REDACTION,
        }

    @property
    def requires_approval(self) -> bool:
        """Convenience helper for review-gated outcomes."""
        return self.effect == PolicyEffect.REQUIRE_APPROVAL

    @classmethod
    def allow_decision(
        cls,
        *,
        reason: str = "",
        capability_id: str | None = None,
        execution_profile_id: str | None = None,
        rule_id: str = "allow.default",
    ) -> PolicyDecision:
        return cls(
            effect=PolicyEffect.ALLOW,
            reason=reason,
            capability_id=capability_id,
            execution_profile_id=execution_profile_id,
            rule_id=rule_id,
        )

    @classmethod
    def deny(
        cls,
        *,
        reason: str,
        capability_id: str | None = None,
        execution_profile_id: str | None = None,
        rule_id: str = "deny.default",
    ) -> PolicyDecision:
        return cls(
            effect=PolicyEffect.DENY,
            reason=reason,
            capability_id=capability_id,
            execution_profile_id=execution_profile_id,
            rule_id=rule_id,
        )

    @classmethod
    def require_approval(
        cls,
        *,
        reason: str,
        capability_id: str | None = None,
        execution_profile_id: str | None = None,
        rule_id: str = "approval.required",
    ) -> PolicyDecision:
        return cls(
            effect=PolicyEffect.REQUIRE_APPROVAL,
            reason=reason,
            capability_id=capability_id,
            execution_profile_id=execution_profile_id,
            rule_id=rule_id,
        )

    @classmethod
    def allow_with_restrictions(
        cls,
        *,
        reason: str,
        restrictions: dict[str, object],
        capability_id: str | None = None,
        execution_profile_id: str | None = None,
        rule_id: str = "allow.restricted",
    ) -> PolicyDecision:
        return cls(
            effect=PolicyEffect.ALLOW_WITH_RESTRICTIONS,
            reason=reason,
            capability_id=capability_id,
            execution_profile_id=execution_profile_id,
            restrictions=restrictions,
            rule_id=rule_id,
        )

    @classmethod
    def allow_with_redaction(
        cls,
        *,
        reason: str,
        redactions: tuple[str, ...],
        capability_id: str | None = None,
        execution_profile_id: str | None = None,
        rule_id: str = "allow.redacted",
    ) -> PolicyDecision:
        return cls(
            effect=PolicyEffect.ALLOW_WITH_REDACTION,
            reason=reason,
            capability_id=capability_id,
            execution_profile_id=execution_profile_id,
            redactions=redactions,
            rule_id=rule_id,
        )
