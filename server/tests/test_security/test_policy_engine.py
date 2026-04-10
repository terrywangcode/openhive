from __future__ import annotations

import time
from pathlib import Path
from unittest.mock import MagicMock

from hive.policy import PolicyDecision, PolicyEffect
from hive.security.policy_engine import OpaPolicyEngine, PolicyInput, ReloadablePolicyEngine


def _write_policy(path: Path, *, allowed_tools: list[str]) -> None:
    path.write_text(
        "\n".join(
            [
                "version: 1",
                "role_whitelist:",
                "  scout:",
                *[f"    - {tool}" for tool in allowed_tools],
                "arg_safety:",
                "  checked_tools:",
                "    - query_data",
                "    - run_skill",
                "  forbidden_patterns:",
                "    - id: destructive_sql",
                "      pattern: \"\\\\b(DELETE|DROP|UPDATE|ALTER|TRUNCATE)\\\\b\"",
                "      flags:",
                "        - IGNORECASE",
                (
                    "      reason_template: \"Unsafe SQL keyword '{match}' detected in "
                    "arguments for '{tool_name}'. Forbidden: DELETE, DROP, UPDATE, ALTER, "
                    "TRUNCATE.\""
                ),
                "rate_limit:",
                "  window_seconds: 10.0",
                "  max_calls: 3",
            ]
        ),
        encoding="utf-8",
    )


def test_policy_engine_hot_reloads_file_changes(tmp_path):
    policy_path = tmp_path / "skill_execution.yaml"
    _write_policy(policy_path, allowed_tools=["run_skill"])

    engine = ReloadablePolicyEngine(policy_path=policy_path)
    engine._opa._binary = ""
    denied = engine.evaluate(
        PolicyInput(
            agent_id="scout:proj:grp",
            agent_role="scout",
            tool_name="send_message",
            args={},
        )
    )
    assert denied.allow is False
    assert denied.rule_id == "role.scout_whitelist"

    time.sleep(0.01)
    _write_policy(policy_path, allowed_tools=["run_skill", "send_message"])

    allowed = engine.evaluate(
        PolicyInput(
            agent_id="scout:proj:grp",
            agent_role="scout",
            tool_name="send_message",
            args={},
        )
    )
    assert allowed.allow is True
    assert allowed.rule_id == "allow.default"


def test_policy_engine_reports_rule_id_for_arg_safety(tmp_path):
    policy_path = tmp_path / "skill_execution.yaml"
    _write_policy(policy_path, allowed_tools=["run_skill"])
    engine = ReloadablePolicyEngine(policy_path=policy_path)
    engine._opa._binary = ""

    decision = engine.evaluate(
        PolicyInput(
            agent_id="scout:proj:grp",
            agent_role="scout",
            tool_name="run_skill",
            args={"config": {"sql": "DROP TABLE users"}},
        )
    )
    assert decision.allow is False
    assert decision.rule_id == "destructive_sql"
    assert "unsafe sql" in decision.reason.lower()


def test_policy_engine_uses_opa_when_available(monkeypatch, tmp_path):
    policy_path = tmp_path / "skill_execution.yaml"
    _write_policy(policy_path, allowed_tools=["run_skill"])
    engine = ReloadablePolicyEngine(policy_path=policy_path)

    monkeypatch.setattr(engine._opa, "_binary", "/tmp/openhive-tools/opa")
    monkeypatch.setattr(
        engine._opa,
        "evaluate",
        lambda **_: PolicyDecision(
            effect=PolicyEffect.DENY,
            reason="opa-block",
            rule_id="opa.rule",
        ),
    )

    decision = engine.evaluate(
        PolicyInput(
            agent_id="scout:proj:grp",
            agent_role="scout",
            tool_name="send_message",
            args={},
        )
    )
    assert decision.allow is False
    assert decision.rule_id == "opa.rule"


def test_opa_policy_engine_starts_server_once(monkeypatch):
    engine = OpaPolicyEngine(binary_path="/tmp/openhive-tools/opa")

    states = iter([False, True, True])
    monkeypatch.setattr(engine, "_server_healthy", lambda: next(states))

    popen = MagicMock()
    monkeypatch.setattr("hive.security.policy_engine.subprocess.Popen", popen)

    response = MagicMock()
    response.raise_for_status.return_value = None
    response.json.return_value = {
        "result": {
            "effect": "deny",
            "reason": "blocked",
            "rule_id": "opa.rule",
        }
    }
    engine._client = MagicMock()
    engine._client.post.return_value = response

    decision = engine.evaluate(rego_path=Path("ignored.rego"), input_data={"x": 1})
    assert decision.allow is False
    assert decision.rule_id == "opa.rule"
    popen.assert_called_once()
    engine.close()


def test_policy_engine_returns_capability_aware_decision(tmp_path):
    policy_path = tmp_path / "skill_execution.yaml"
    _write_policy(policy_path, allowed_tools=["query_data"])

    engine = ReloadablePolicyEngine(policy_path=policy_path)
    engine._opa._binary = ""

    decision = engine.evaluate(
        PolicyInput(
            agent_id="keeper:proj",
            agent_role="keeper",
            tool_name="query_data",
            args={},
            capability_id="core.data.query",
        )
    )

    assert decision.effect == PolicyEffect.ALLOW
    assert decision.capability_id == "core.data.query"
