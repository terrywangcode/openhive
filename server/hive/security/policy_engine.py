"""Reloadable file-backed policy engine for tool-call validation.

This moves the validator rules out of hardcoded Python constants and into a
policy file that can be edited without restarting the process. A Rego mirror is
kept under ``server/policy/skill_execution.rego`` for future OPA sidecar use;
the in-process evaluator currently reads the YAML policy for low-latency local
execution.
"""

from __future__ import annotations

import atexit
import os
import re
import shutil
import subprocess
import time
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import httpx
import structlog
import yaml

from hive.policy import PolicyDecision, PolicyEffect

logger = structlog.get_logger("hive.security.policy_engine")


@dataclass(frozen=True)
class PolicyInput:
    agent_id: str
    agent_role: str
    tool_name: str
    args: dict
    args_text: str = ""
    capability_id: str | None = None


@dataclass(frozen=True)
class CompiledPattern:
    rule_id: str
    regex: re.Pattern[str]
    reason_template: str


@dataclass(frozen=True)
class PolicyConfig:
    role_whitelist: dict[str, frozenset[str]]
    checked_tools: frozenset[str]
    forbidden_patterns: tuple[CompiledPattern, ...]
    rate_window_seconds: float
    rate_max_calls: int


def default_policy_path() -> Path:
    return Path(__file__).resolve().parents[2] / "policy" / "skill_execution.yaml"


class ReloadablePolicyEngine:
    """Stateful hot-reloadable policy evaluator.

    The file content is reloaded lazily when the source file mtime changes.
    Rate-limit state is kept in-process and survives policy file edits.
    """

    def __init__(self, policy_path: Path | None = None) -> None:
        self._policy_path = policy_path or default_policy_path()
        self._loaded_mtime_ns: int | None = None
        self._config: PolicyConfig | None = None
        self._call_log: dict[tuple[str, str], list[float]] = defaultdict(list)
        self._opa = OpaPolicyEngine()

    def evaluate(self, policy_input: PolicyInput, *, record_rate_limit: bool = True) -> PolicyDecision:
        if self._opa.is_available:
            return self._evaluate_with_opa(policy_input, record_rate_limit=record_rate_limit)

        config = self._load_if_needed()

        role_tools = config.role_whitelist.get(policy_input.agent_role)
        if role_tools is not None and policy_input.tool_name not in role_tools:
            decision = PolicyDecision(
                effect=PolicyEffect.DENY,
                reason=(
                    f"Role whitelist: tool {policy_input.tool_name!r} is not permitted for "
                    f"{policy_input.agent_role.capitalize()} agents. Allowed: {sorted(role_tools)}"
                ),
                capability_id=policy_input.capability_id,
                rule_id=f"role.{policy_input.agent_role}_whitelist",
            )
            self._log_decision(policy_input, decision)
            return decision

        if policy_input.tool_name in config.checked_tools:
            args_text = _flatten_to_str(policy_input.args)
            for pattern in config.forbidden_patterns:
                match = pattern.regex.search(args_text)
                if match:
                    decision = PolicyDecision(
                        effect=PolicyEffect.DENY,
                        reason=pattern.reason_template.format(
                            match=match.group(),
                            tool_name=policy_input.tool_name,
                            agent_role=policy_input.agent_role,
                        ),
                        capability_id=policy_input.capability_id,
                        rule_id=pattern.rule_id,
                    )
                    self._log_decision(policy_input, decision)
                    return decision

        rate_reason = self._check_rate_limit(
            agent_id=policy_input.agent_id,
            tool_name=policy_input.tool_name,
            window_seconds=config.rate_window_seconds,
            max_calls=config.rate_max_calls,
            record_call=record_rate_limit,
        )
        if rate_reason is not None:
            decision = PolicyDecision(
                effect=PolicyEffect.DENY,
                reason=rate_reason,
                capability_id=policy_input.capability_id,
                rule_id="rate.tool_call_window",
            )
            self._log_decision(policy_input, decision)
            return decision

        decision = PolicyDecision.allow_decision(capability_id=policy_input.capability_id)
        self._log_decision(policy_input, decision)
        return decision

    def _evaluate_with_opa(self, policy_input: PolicyInput, *, record_rate_limit: bool) -> PolicyDecision:
        config = self._load_if_needed()
        current_count = self._current_call_count(
            agent_id=policy_input.agent_id,
            tool_name=policy_input.tool_name,
            window_seconds=config.rate_window_seconds,
        )
        decision = self._opa.evaluate(
            rego_path=default_rego_policy_path(),
            input_data={
                "agent_id": policy_input.agent_id,
                "agent_role": policy_input.agent_role,
                "tool_name": policy_input.tool_name,
                "args": policy_input.args,
                "args_text": _flatten_to_str(policy_input.args),
                "capability_id": policy_input.capability_id,
                "rate": {
                    "current_count": current_count,
                    "max_calls": config.rate_max_calls,
                    "window_seconds": config.rate_window_seconds,
                },
            },
        )
        if decision.allow and record_rate_limit:
            self._record_call(policy_input.agent_id, policy_input.tool_name)
        self._log_decision(policy_input, decision)
        return decision

    def _load_if_needed(self) -> PolicyConfig:
        stat = self._policy_path.stat()
        mtime_ns = stat.st_mtime_ns
        if self._config is not None and self._loaded_mtime_ns == mtime_ns:
            return self._config

        data = yaml.safe_load(self._policy_path.read_text(encoding="utf-8")) or {}
        role_whitelist = {role: frozenset(tools) for role, tools in (data.get("role_whitelist") or {}).items()}
        arg_safety = data.get("arg_safety") or {}
        patterns: list[CompiledPattern] = []
        for item in arg_safety.get("forbidden_patterns", []):
            flags = 0
            for flag_name in item.get("flags", []):
                flags |= getattr(re, flag_name)
            patterns.append(
                CompiledPattern(
                    rule_id=item["id"],
                    regex=re.compile(item["pattern"], flags),
                    reason_template=item["reason_template"],
                )
            )

        rate_cfg = data.get("rate_limit") or {}
        self._config = PolicyConfig(
            role_whitelist=role_whitelist,
            checked_tools=frozenset(arg_safety.get("checked_tools", [])),
            forbidden_patterns=tuple(patterns),
            rate_window_seconds=float(rate_cfg.get("window_seconds", 10.0)),
            rate_max_calls=int(rate_cfg.get("max_calls", 3)),
        )
        self._loaded_mtime_ns = mtime_ns
        logger.info("policy_engine.reloaded", path=str(self._policy_path))
        return self._config

    def _check_rate_limit(
        self,
        *,
        agent_id: str,
        tool_name: str,
        window_seconds: float,
        max_calls: int,
        record_call: bool = True,
    ) -> str | None:
        key = (agent_id, tool_name)
        now = time.monotonic()
        self._call_log[key] = [ts for ts in self._call_log[key] if now - ts < window_seconds]
        if len(self._call_log[key]) >= max_calls:
            return (
                f"Rate limit exceeded for tool {tool_name!r}: "
                f"max {max_calls} calls per {window_seconds:.0f} s per agent."
            )
        if record_call:
            self._call_log[key].append(now)
        return None

    def _current_call_count(
        self,
        *,
        agent_id: str,
        tool_name: str,
        window_seconds: float,
    ) -> int:
        key = (agent_id, tool_name)
        now = time.monotonic()
        self._call_log[key] = [ts for ts in self._call_log[key] if now - ts < window_seconds]
        return len(self._call_log[key])

    def _record_call(self, agent_id: str, tool_name: str) -> None:
        self._call_log[(agent_id, tool_name)].append(time.monotonic())

    @staticmethod
    def _log_decision(policy_input: PolicyInput, decision: PolicyDecision) -> None:
        logger.info(
            "policy_engine.decision",
            agent_id=policy_input.agent_id,
            role=policy_input.agent_role,
            tool=policy_input.tool_name,
            effect=decision.effect.value,
            allow=decision.allow,
            capability_id=decision.capability_id,
            rule_id=decision.rule_id,
            reason=decision.reason,
        )


def _flatten_to_str(obj: object) -> str:
    if isinstance(obj, str):
        return obj
    if isinstance(obj, dict):
        return " ".join(_flatten_to_str(v) for v in obj.values())
    if isinstance(obj, list):
        return " ".join(_flatten_to_str(item) for item in obj)
    return str(obj)


def default_rego_policy_path() -> Path:
    return Path(__file__).resolve().parents[2] / "policy" / "skill_execution.rego"


class OpaPolicyEngine:
    """Persistent OPA server client with file-watch reload."""

    def __init__(self, binary_path: str | None = None) -> None:
        configured = binary_path or os.getenv("HIVE_OPA_BINARY", "")
        self._binary = configured or shutil.which("opa") or ""
        self._port = int(os.getenv("HIVE_OPA_PORT", "8185"))
        self._process: subprocess.Popen[str] | None = None
        self._policy_dir = default_rego_policy_path().parent
        self._client = httpx.Client(timeout=1.0)
        atexit.register(self.close)

    @property
    def is_available(self) -> bool:
        return bool(self._binary)

    def evaluate(self, *, rego_path: Path, input_data: dict) -> PolicyDecision:
        if not self._binary:
            raise RuntimeError("OPA binary is not available")
        self._ensure_server()
        response = self._client.post(
            self._url("/v1/data/openhive/skill/decision"),
            json={"input": input_data},
        )
        response.raise_for_status()
        value = response.json()["result"]
        effect_value = value.get("effect")
        effect = (
            PolicyEffect(effect_value)
            if effect_value
            else (PolicyEffect.ALLOW if bool(value.get("allow", False)) else PolicyEffect.DENY)
        )
        return PolicyDecision(
            effect=effect,
            reason=str(value.get("reason", "")),
            capability_id=_string_or_none(value.get("capability_id")),
            execution_profile_id=_string_or_none(value.get("execution_profile_id")),
            redactions=tuple(str(item) for item in value.get("redactions", []) or []),
            restrictions=dict(value.get("restrictions") or {}),
            rule_id=str(value.get("rule_id", "allow.default")),
        )

    def close(self) -> None:
        if self._process is None:
            return
        if self._process.poll() is None:
            self._process.terminate()
            try:
                self._process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._process.kill()
        self._process = None

    def _ensure_server(self) -> None:
        if self._server_healthy():
            return
        self.close()
        self._process = subprocess.Popen(
            [
                self._binary,
                "run",
                "-s",
                "-a",
                f"127.0.0.1:{self._port}",
                "-w",
                str(self._policy_dir),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            text=True,
        )
        deadline = time.time() + 5.0
        while time.time() < deadline:
            if self._server_healthy():
                return
            time.sleep(0.05)
        raise RuntimeError("OPA server did not become healthy in time")

    def _server_healthy(self) -> bool:
        try:
            response = self._client.get(self._url("/health"))
            return response.status_code == 200
        except Exception:
            return False

    def _url(self, path: str) -> str:
        return f"http://127.0.0.1:{self._port}{path}"


def _string_or_none(value: object) -> str | None:
    if isinstance(value, str) and value:
        return value
    return None
