"""Tests for SkillCallValidator — issue #27.

Verifies the three rule layers:
  1. Role whitelist:  Scout may only call run_skill / send_message / record_signal
  2. Arg safety:      SQL-like destructive keywords blocked in query_data / run_skill args
  3. Rate limit:      same tool max 3 calls per 10 s per agent
"""

from __future__ import annotations

import pytest

from hive.agent.scope import AgentScope
from hive.policy import PolicyEffect


def _scope(role: str, agent_id: str = "test_agent") -> AgentScope:
    return AgentScope(project_id="proj_test", agent_id=agent_id, group_id="grp_1" if role == "scout" else None)


# ---------------------------------------------------------------------------
# Rule 1 — Role whitelist
# ---------------------------------------------------------------------------


def test_scout_allowed_tools_pass():
    """Scout calling allowed tools → allowed."""
    from hive.security.skill_call_validator import SkillCallValidator

    v = SkillCallValidator()
    scope = _scope("scout")
    for tool in (
        "discover_capabilities",
        "list_assigned_skills",
        "run_skill",
        "search_live",
        "send_message",
        "record_signal",
        "recall_memory",
    ):
        allowed, reason = v.validate(scope, tool, {})
        assert allowed, f"Expected {tool!r} to be allowed for scout, got: {reason}"


def test_scout_blocked_from_keeper_tool():
    """Scout calling a Keeper-only tool → blocked."""
    from hive.security.skill_call_validator import SkillCallValidator

    v = SkillCallValidator()
    scope = _scope("scout")
    for tool in (
        "create_scout",
        "install_skill",
        "install_keeper_skill",
        "run_keeper_skill",
        "deploy_pipeline",
        "update_config",
        "approve_change",
    ):
        allowed, reason = v.validate(scope, tool, {})
        assert not allowed, f"Expected {tool!r} to be blocked for scout"
        assert "not permitted" in reason.lower() or "whitelist" in reason.lower() or "role" in reason.lower()


def test_keeper_all_tools_pass_whitelist():
    """Keeper calling Keeper-whitelisted tools → allowed."""
    from hive.security.skill_call_validator import SkillCallValidator

    v = SkillCallValidator()
    scope = _scope("keeper")
    for tool in (
        "discover_capabilities",
        "browser_open_session",
        "browser_navigate",
        "browser_wait_for",
        "browser_snapshot",
        "browser_interact",
        "browser_close_session",
        "list_assigned_skills",
        "start_dev_task",
        "get_dev_task_status",
        "create_scout",
        "install_keeper_skill",
        "install_skill",
        "run_keeper_skill",
        "query_data",
        "notify_pm",
    ):
        allowed, reason = v.validate(scope, tool, {})
        assert allowed, f"Expected {tool!r} to pass whitelist for keeper, got: {reason}"


# ---------------------------------------------------------------------------
# Rule 2 — Arg safety (SQL injection guard)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("bad_keyword", ["DELETE", "DROP", "UPDATE", "ALTER", "TRUNCATE"])
def test_query_data_blocks_destructive_sql(bad_keyword):
    """query_data with destructive SQL keyword in args → blocked."""
    from hive.security.skill_call_validator import SkillCallValidator

    v = SkillCallValidator()
    scope = _scope("keeper")
    allowed, reason = v.validate(scope, "query_data", {"query": f"SELECT * FROM t; {bad_keyword} TABLE t"})
    assert not allowed, f"Expected {bad_keyword!r} to be blocked in query_data"
    assert "unsafe" in reason.lower() or "sql" in reason.lower() or "forbidden" in reason.lower()


def test_run_skill_blocks_destructive_sql():
    """run_skill with DROP in skill config → blocked."""
    from hive.security.skill_call_validator import SkillCallValidator

    v = SkillCallValidator()
    scope = _scope("scout")
    allowed, reason = v.validate(scope, "run_skill", {"config": {"sql": "DROP TABLE users"}})
    assert not allowed


def test_safe_query_passes_arg_check():
    """Normal SELECT query → allowed."""
    from hive.security.skill_call_validator import SkillCallValidator

    v = SkillCallValidator()
    scope = _scope("keeper")
    allowed, _ = v.validate(scope, "query_data", {"query_type": "signal_count"})
    assert allowed


def test_validator_returns_capability_aware_policy_decision():
    from hive.security.skill_call_validator import SkillCallValidator

    v = SkillCallValidator()
    scope = _scope("keeper")

    decision = v.decide(scope, "query_data", {"query_type": "signal_count"})

    assert decision.effect == PolicyEffect.ALLOW
    assert decision.capability_id == "core.data.query"


# ---------------------------------------------------------------------------
# Rule 3 — Rate limiting (max 3 calls per 10 s per agent per tool)
# ---------------------------------------------------------------------------


def test_rate_limit_allows_first_three_calls():
    """First 3 calls within 10 s → all allowed."""
    from hive.security.skill_call_validator import SkillCallValidator

    v = SkillCallValidator()
    scope = _scope("keeper", agent_id="keeper:proj_rl")
    for _ in range(3):
        allowed, reason = v.validate(scope, "query_data", {})
        assert allowed, f"Expected call to be allowed, got: {reason}"


def test_rate_limit_blocks_fourth_call_within_window():
    """4th call to same tool within 10 s → rate-limited."""
    from hive.security.skill_call_validator import SkillCallValidator

    v = SkillCallValidator()
    scope = _scope("keeper", agent_id="keeper:proj_rl2")
    for _ in range(3):
        v.validate(scope, "notify_pm", {})
    allowed, reason = v.validate(scope, "notify_pm", {})
    assert not allowed, "Expected 4th call to be rate-limited"
    assert "rate" in reason.lower() or "limit" in reason.lower()


def test_validate_for_plan_keeps_rate_limit_available_for_execution():
    """Planning previews enforce policy without consuming execution rate budget."""
    from hive.security.skill_call_validator import SkillCallValidator

    v = SkillCallValidator()
    scope = _scope("keeper", agent_id="keeper:proj_rl_preview")

    for _ in range(5):
        allowed, reason = v.validate_for_plan(scope, "notify_pm", {})
        assert allowed, reason

    for _ in range(3):
        allowed, reason = v.validate(scope, "notify_pm", {})
        assert allowed, reason
    allowed, reason = v.validate(scope, "notify_pm", {})
    assert not allowed, "Expected execution calls, not planning previews, to consume rate limit"
    assert "rate" in reason.lower() or "limit" in reason.lower()


def test_rate_limit_different_tools_independent():
    """Rate limits are per tool — 3 calls to tool A don't block tool B."""
    from hive.security.skill_call_validator import SkillCallValidator

    v = SkillCallValidator()
    scope = _scope("keeper", agent_id="keeper:proj_rl3")
    for _ in range(3):
        v.validate(scope, "query_data", {})
    allowed, _ = v.validate(scope, "notify_pm", {})
    assert allowed, "Tool B should not be affected by tool A's rate limit"


def test_rate_limit_expires_after_window(monkeypatch):
    """Calls older than 10 s slide out of the window — 4th call allowed after expiry."""
    from hive.security.skill_call_validator import SkillCallValidator

    v = SkillCallValidator()
    scope = _scope("keeper", agent_id="keeper:proj_rl4")

    fake_now = [0.0]
    monkeypatch.setattr("hive.security.policy_engine.time.monotonic", lambda: fake_now[0])

    # 3 calls at t=0
    for _ in range(3):
        v.validate(scope, "query_data", {})

    # Advance time past the 10 s window
    fake_now[0] = 11.0
    allowed, _ = v.validate(scope, "query_data", {})
    assert allowed, "Expected call to be allowed after rate-limit window expires"
