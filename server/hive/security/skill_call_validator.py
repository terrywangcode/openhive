"""SkillCallValidator — reloadable policy-backed pre-execution gate for tool calls."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import structlog

from hive.capabilities.bindings import resolve_tool_capability_ids
from hive.policy import PolicyDecision
from hive.security.policy_engine import PolicyInput, ReloadablePolicyEngine

if TYPE_CHECKING:
    from hive.agent.scope import AgentScope

logger = structlog.get_logger("hive.security.skill_call_validator")


class SkillCallValidator:
    """Thin client around the reloadable policy engine."""

    def __init__(self, policy_path: Path | None = None) -> None:
        self._engine = ReloadablePolicyEngine(policy_path=policy_path)

    def validate(
        self,
        scope: AgentScope,
        tool_name: str,
        args: dict,
    ) -> tuple[bool, str]:
        """Validate a pending tool call against all rules.

        Returns:
            (True, "") when the call is permitted.
            (False, reason) when any rule blocks the call.
        """
        decision = self.decide(scope, tool_name, args)
        if not decision.allow:
            logger.warning(
                "validator.blocked",
                agent_id=scope.agent_id,
                tool=tool_name,
                capability_id=decision.capability_id,
                rule_id=decision.rule_id,
                reason=decision.reason,
            )
            return False, decision.reason

        return True, ""

    def validate_for_plan(
        self,
        scope: AgentScope,
        tool_name: str,
        args: dict,
    ) -> tuple[bool, str]:
        """Validate a planning preview without consuming execution rate limits."""
        decision = self.decide(scope, tool_name, args, record_rate_limit=False)
        if not decision.allow:
            return False, decision.reason
        return True, ""

    def decide(
        self,
        scope: AgentScope,
        tool_name: str,
        args: dict,
        *,
        record_rate_limit: bool = True,
    ) -> PolicyDecision:
        """Return the structured policy decision for a pending tool call."""
        capability_ids = resolve_tool_capability_ids(tool_name)
        return self._engine.evaluate(
            PolicyInput(
                agent_id=scope.agent_id,
                agent_role=self._derive_role(scope),
                tool_name=tool_name,
                args=args,
                capability_id=capability_ids[0] if capability_ids else None,
            ),
            record_rate_limit=record_rate_limit,
        )

    @staticmethod
    def _derive_role(scope: AgentScope) -> str:
        """Derive agent role from agent_id prefix (e.g. 'scout:proj:grp').

        Falls back to checking group_id presence when the prefix is absent
        (e.g. test or legacy agent_ids).
        """
        prefix = scope.agent_id.split(":")[0].lower()
        if prefix in ("scout", "keeper", "queen"):
            return prefix
        # Fallback: agents scoped to a group are Scouts
        return "scout" if scope.group_id is not None else "keeper"
