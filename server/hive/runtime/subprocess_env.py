"""Secret-safe environment construction for OpenHive subprocesses."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal

SubprocessBaseEnvMode = Literal["empty", "safe"]

_SAFE_BASE_ENV_NAMES = frozenset(
    {
        "HOME",
        "LANG",
        "LC_ALL",
        "LC_CTYPE",
        "PATH",
        "PYTHONPATH",
        "TMP",
        "TMPDIR",
        "TEMP",
        "TZ",
        "VIRTUAL_ENV",
    }
)

_BLOCKED_EXACT_ENV_NAMES = frozenset(
    {
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_BASE_URL",
        "AWS_ACCESS_KEY_ID",
        "AWS_SECRET_ACCESS_KEY",
        "AWS_SESSION_TOKEN",
        "AZURE_CLIENT_SECRET",
        "AZURE_OPENAI_API_KEY",
        "AZURE_OPENAI_ENDPOINT",
        "DATABASE_URL",
        "DASHBOARD_SESSION_SECRET",
        "DB_PASSWORD",
        "DINGTALK_CLIENT_SECRET",
        "FEISHU_APP_SECRET",
        "GITHUB_TOKEN",
        "GOOGLE_APPLICATION_CREDENTIALS",
        "HIVE_GATEWAY_INTERNAL_SECRET",
        "HIVE_INTERNAL_SECRET",
        "HIVE_SANDBOX_WORKSPACE_APPLY_RELAY_TOKEN",
        "OPENAI_API_KEY",
        "OPENAI_BASE_URL",
        "PGPASSWORD",
        "REDIS_URL",
        "SESSION_SECRET",
        "TELEGRAM_BOT_TOKEN",
    }
)
_BLOCKED_ENV_SUFFIXES = (
    "_API_KEY",
    "_APP_SECRET",
    "_CLIENT_SECRET",
    "_PASSWORD",
    "_PRIVATE_KEY",
    "_SECRET",
    "_SESSION_SECRET",
    "_TASK_TOKEN",
    "_TOKEN",
)
_BLOCKED_ENV_PREFIXES = (
    "AWS_",
    "AZURE_",
    "GCP_",
    "GOOGLE_",
)
_BLOCKED_PROVIDER_BASE_URLS = frozenset(
    {
        "ANTHROPIC_BASE_URL",
        "AZURE_OPENAI_ENDPOINT",
        "DASHSCOPE_BASE_URL",
        "OPENAI_BASE_URL",
        "QWEN_BASE_URL",
    }
)
_DEFAULT_PATH = "/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"


@dataclass(frozen=True, slots=True)
class SubprocessEnvPolicy:
    """Subprocess environment request with explicit secret-boundary semantics."""

    inherit_parent_env: bool = False
    base_env_mode: SubprocessBaseEnvMode = "safe"
    allowed_env_names: frozenset[str] = field(default_factory=frozenset)
    explicit_env: Mapping[str, str] = field(default_factory=dict)
    secret_env: Mapping[str, str] = field(default_factory=dict)
    redaction_label: str = "[redacted subprocess env]"


@dataclass(frozen=True, slots=True)
class SubprocessEnvMetadata:
    """Value-free metadata safe for spans, events, and run handles."""

    mode: str = "safe"
    inherit_parent_env: bool = False
    base_env_mode: SubprocessBaseEnvMode = "safe"
    explicit_env_keys: tuple[str, ...] = ()
    secret_env_keys: tuple[str, ...] = ()
    allowed_env_names: tuple[str, ...] = ()
    blocked_env_keys: tuple[str, ...] = ()
    blocked_env_count: int = 0
    redaction_label: str = "[redacted subprocess env]"

    def to_event_payload(self) -> dict[str, object]:
        """Return a stable, value-free payload for runtime events."""

        return {
            "mode": self.mode,
            "inherit_parent_env": self.inherit_parent_env,
            "base_env_mode": self.base_env_mode,
            "explicit_env_keys": list(self.explicit_env_keys),
            "secret_env_keys": list(self.secret_env_keys),
            "allowed_env_names": list(self.allowed_env_names),
            "blocked_env_keys": list(self.blocked_env_keys),
            "blocked_env_count": self.blocked_env_count,
            "redaction_label": self.redaction_label,
        }


@dataclass(frozen=True, slots=True)
class SubprocessEnvBuildResult:
    """Built subprocess env plus value-free metadata about filtering."""

    env: dict[str, str]
    metadata: SubprocessEnvMetadata

    @property
    def inherited_parent_env(self) -> bool:
        """Compatibility alias for older call sites/tests."""

        return self.metadata.inherit_parent_env

    @property
    def blocked_parent_keys(self) -> tuple[str, ...]:
        """Compatibility alias for older call sites/tests."""

        return self.metadata.blocked_env_keys

    @property
    def explicit_keys(self) -> tuple[str, ...]:
        """Compatibility alias for older call sites/tests."""

        return self.metadata.explicit_env_keys


def is_blocked_env_name(name: str) -> bool:
    """Return True when *name* is treated as secret-bearing by default."""

    upper_name = name.upper()
    if upper_name in _BLOCKED_EXACT_ENV_NAMES or upper_name in _BLOCKED_PROVIDER_BASE_URLS:
        return True
    if upper_name.startswith(_BLOCKED_ENV_PREFIXES):
        return True
    return upper_name.endswith(_BLOCKED_ENV_SUFFIXES)


def is_sensitive_env_name(name: str) -> bool:
    """Compatibility alias for the secret-bearing env-name classifier."""

    return is_blocked_env_name(name)


def build_subprocess_env(
    policy: SubprocessEnvPolicy | None = None,
    *,
    parent_env: Mapping[str, str] | None = None,
    explicit_env: Mapping[str, str] | None = None,
    inherit_parent_env: bool = True,
    allowed_parent_env_names: tuple[str, ...] = (),
    allowed_env_names: frozenset[str] | tuple[str, ...] = frozenset(),
    base_env: Mapping[str, str] | None = None,
    base_env_mode: SubprocessBaseEnvMode = "safe",
    secret_env: Mapping[str, str] | None = None,
) -> SubprocessEnvBuildResult:
    """Build a subprocess env while blocking secret-like names by default."""

    if policy is None:
        policy = SubprocessEnvPolicy(
            inherit_parent_env=inherit_parent_env,
            base_env_mode=base_env_mode,
            allowed_env_names=frozenset({*allowed_parent_env_names, *allowed_env_names}),
            explicit_env=dict(explicit_env or {}),
            secret_env=dict(secret_env or {}),
        )
    source = parent_env if parent_env is not None else base_env if base_env is not None else os.environ
    return _build_from_policy(policy, source)


def _build_from_policy(policy: SubprocessEnvPolicy, source: Mapping[str, str]) -> SubprocessEnvBuildResult:
    allowed_names = frozenset(name.upper() for name in policy.allowed_env_names)
    env: dict[str, str] = {}
    blocked_keys: set[str] = set()

    if policy.base_env_mode == "safe":
        for key, value in source.items():
            if key.upper() in _SAFE_BASE_ENV_NAMES and value:
                env[str(key)] = str(value)
        env.setdefault("PATH", str(source.get("PATH") or os.defpath or _DEFAULT_PATH))
        env.setdefault("LANG", str(source.get("LANG") or "C.UTF-8"))
        env.setdefault("HOME", str(source.get("HOME") or os.getcwd()))

    if policy.inherit_parent_env:
        for key, value in source.items():
            _merge_env_value(
                env,
                blocked_keys,
                key=str(key),
                value=str(value),
                allowed_names=allowed_names,
                require_allowlist=False,
            )

    for key, value in policy.explicit_env.items():
        _merge_env_value(
            env,
            blocked_keys,
            key=str(key),
            value=str(value),
            allowed_names=allowed_names,
            require_allowlist=False,
        )

    for key, value in policy.secret_env.items():
        _merge_env_value(
            env,
            blocked_keys,
            key=str(key),
            value=str(value),
            allowed_names=allowed_names,
            require_allowlist=True,
        )

    explicit_keys = tuple(sorted(str(key) for key in policy.explicit_env))
    secret_keys = tuple(sorted(str(key) for key in policy.secret_env))
    metadata = SubprocessEnvMetadata(
        mode="inherit_filtered" if policy.inherit_parent_env else "minimal",
        inherit_parent_env=policy.inherit_parent_env,
        base_env_mode=policy.base_env_mode,
        explicit_env_keys=explicit_keys,
        secret_env_keys=secret_keys,
        allowed_env_names=tuple(sorted(policy.allowed_env_names)),
        blocked_env_keys=tuple(sorted(blocked_keys)),
        blocked_env_count=len(blocked_keys),
        redaction_label=policy.redaction_label,
    )
    return SubprocessEnvBuildResult(env=env, metadata=metadata)


def _merge_env_value(
    env: dict[str, str],
    blocked_keys: set[str],
    *,
    key: str,
    value: str,
    allowed_names: frozenset[str],
    require_allowlist: bool,
) -> None:
    upper_key = key.upper()
    is_allowed = upper_key in allowed_names
    if require_allowlist and not is_allowed:
        blocked_keys.add(key)
        env.pop(key, None)
        return
    if is_blocked_env_name(key) and not is_allowed:
        blocked_keys.add(key)
        env.pop(key, None)
        return
    env[key] = value
