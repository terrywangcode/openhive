"""SkillCallValidator — rule-based pre-execution gate for LLM tool_calls.

Sits between the LLM response and ToolRegistry.execute().
Pure rule evaluation: no I/O, no LLM calls, < 1 ms.

Three rule layers (evaluated in order, first failure wins):
  1. Role whitelist  — Scout may only call Scout-approved tools.
  2. Arg safety      — Destructive SQL keywords blocked in query/skill args.
  3. Rate limit      — Max 3 calls per tool per 10 s per agent (sliding window).

Inspired by NoDeskClaw's centralised security evaluation + EdgeClaw's rule engine.
"""

from __future__ import annotations

import re
import time
from collections import defaultdict
from typing import TYPE_CHECKING

import structlog

if TYPE_CHECKING:
    from hive.agent.scope import AgentScope

logger = structlog.get_logger("hive.security.skill_call_validator")

# ---------------------------------------------------------------------------
# Rule 1 — Role whitelist
# ---------------------------------------------------------------------------

# Tools a Scout agent is permitted to call.
# All other roles (keeper, queen) are unrestricted by this rule.
_SCOUT_ALLOWED_TOOLS: frozenset[str] = frozenset(
    {"run_skill", "send_message", "write_feedback"}
)

# ---------------------------------------------------------------------------
# Rule 2 — Arg safety
# ---------------------------------------------------------------------------

# Tools whose arguments undergo SQL injection screening.
_ARG_CHECKED_TOOLS: frozenset[str] = frozenset({"query_data", "run_skill"})

# Regex matching destructive SQL keywords (word-boundary aware, case-insensitive).
_DESTRUCTIVE_SQL_RE = re.compile(
    r"\b(DELETE|DROP|UPDATE|ALTER|TRUNCATE)\b",
    re.IGNORECASE,
)

# ---------------------------------------------------------------------------
# Rule 3 — Rate limit
# ---------------------------------------------------------------------------

_RATE_WINDOW_SECONDS: float = 10.0
_RATE_MAX_CALLS: int = 3


class SkillCallValidator:
    """Stateful (rate-limit window) validator for agent tool calls.

    One instance per ToolRegistry (i.e. per agent lifetime).
    """

    def __init__(self) -> None:
        # (agent_id, tool_name) → list of monotonic timestamps within current window
        self._call_log: dict[tuple[str, str], list[float]] = defaultdict(list)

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
        # Rule 1: role whitelist
        result = self._check_role(scope, tool_name)
        if result is not None:
            logger.warning(
                "validator.blocked.role",
                agent_id=scope.agent_id,
                tool=tool_name,
                reason=result,
            )
            return False, result

        # Rule 2: arg safety
        result = self._check_args(tool_name, args)
        if result is not None:
            logger.warning(
                "validator.blocked.args",
                agent_id=scope.agent_id,
                tool=tool_name,
                reason=result,
            )
            return False, result

        # Rule 3: rate limit
        result = self._check_rate(scope.agent_id, tool_name)
        if result is not None:
            logger.warning(
                "validator.blocked.rate",
                agent_id=scope.agent_id,
                tool=tool_name,
                reason=result,
            )
            return False, result

        return True, ""

    # ------------------------------------------------------------------
    # Private rule implementations
    # ------------------------------------------------------------------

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

    def _check_role(self, scope: AgentScope, tool_name: str) -> str | None:
        """Return a reason string if the role blocks this call, else None."""
        if self._derive_role(scope) != "scout":
            return None
        if tool_name not in _SCOUT_ALLOWED_TOOLS:
            return (
                f"Role whitelist: tool {tool_name!r} is not permitted for Scout agents. "
                f"Allowed: {sorted(_SCOUT_ALLOWED_TOOLS)}"
            )
        return None

    def _check_args(self, tool_name: str, args: dict) -> str | None:
        """Return a reason string if args contain unsafe SQL, else None."""
        if tool_name not in _ARG_CHECKED_TOOLS:
            return None
        args_str = _flatten_to_str(args)
        match = _DESTRUCTIVE_SQL_RE.search(args_str)
        if match:
            return (
                f"Unsafe SQL keyword {match.group()!r} detected in arguments for {tool_name!r}. "
                "Forbidden: DELETE, DROP, UPDATE, ALTER, TRUNCATE."
            )
        return None

    def _check_rate(self, agent_id: str, tool_name: str) -> str | None:
        """Return a reason string if the rate limit is exceeded, else None.

        Advances the sliding window and records the call on success.
        """
        key = (agent_id, tool_name)
        now = time.monotonic()
        # Evict timestamps outside the window
        self._call_log[key] = [
            ts for ts in self._call_log[key] if now - ts < _RATE_WINDOW_SECONDS
        ]
        if len(self._call_log[key]) >= _RATE_MAX_CALLS:
            return (
                f"Rate limit exceeded for tool {tool_name!r}: "
                f"max {_RATE_MAX_CALLS} calls per {_RATE_WINDOW_SECONDS:.0f} s per agent."
            )
        # Record this call
        self._call_log[key].append(now)
        return None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _flatten_to_str(obj: object) -> str:
    """Recursively flatten any dict/list/str into a single string for keyword scanning."""
    if isinstance(obj, str):
        return obj
    if isinstance(obj, dict):
        return " ".join(_flatten_to_str(v) for v in obj.values())
    if isinstance(obj, list):
        return " ".join(_flatten_to_str(item) for item in obj)
    return str(obj)
