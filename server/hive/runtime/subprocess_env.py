"""Central policy for constructing subprocess environments."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass

_SAFE_BASE_KEYS = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR")
_SENSITIVE_EXACT_NAMES = frozenset(
    {
        "DATABASE_URL",
        "DB_PASSWORD",
        "DASHBOARD_SESSION_SECRET",
        "HIVE_INTERNAL_SECRET",
        "HIVE_GATEWAY_INTERNAL_SECRET",
        "FEISHU_APP_SECRET",
        "DINGTALK_CLIENT_SECRET",
        "TELEGRAM_BOT_TOKEN",
    }
)
_SENSITIVE_SUFFIXES = ("_API_KEY", "_SECRET", "_TOKEN", "_PASSWORD", "_PRIVATE_KEY")
_SENSITIVE_PREFIXES = ("AWS_", "GOOGLE_", "AZURE_")


@dataclass(frozen=True)
class SubprocessEnvBuildResult:
    """Built env plus safe metadata about policy effects."""

    env: dict[str, str]
    inherited_parent_env: bool
    blocked_parent_keys: tuple[str, ...]
    explicit_keys: tuple[str, ...]


def build_subprocess_env(
    *,
    explicit_env: Mapping[str, str] | None = None,
    inherit_parent_env: bool = True,
    allowed_parent_env_names: tuple[str, ...] = (),
    base_env: Mapping[str, str] | None = None,
) -> SubprocessEnvBuildResult:
    """Build a subprocess env with sensitive parent keys scrubbed.

    Explicit env values are caller-owned and may include documented direct-env
    exceptions; this helper only reports their names and never persists values.
    """

    allowed_names = {name.upper() for name in allowed_parent_env_names}
    parent_source = dict(base_env) if base_env is not None else dict(os.environ)
    blocked_parent_keys: list[str] = []
    if inherit_parent_env:
        env: dict[str, str] = {}
        for key, value in parent_source.items():
            normalized_key = str(key)
            if is_sensitive_env_name(normalized_key) and normalized_key.upper() not in allowed_names:
                blocked_parent_keys.append(normalized_key)
                continue
            env[normalized_key] = str(value)
    else:
        env = _safe_base_env(parent_source)

    normalized_explicit_env = {str(key): str(value) for key, value in dict(explicit_env or {}).items()}
    env.update(normalized_explicit_env)
    return SubprocessEnvBuildResult(
        env=env,
        inherited_parent_env=inherit_parent_env,
        blocked_parent_keys=tuple(sorted(blocked_parent_keys)),
        explicit_keys=tuple(sorted(normalized_explicit_env)),
    )


def is_sensitive_env_name(name: str) -> bool:
    """Return whether an env var name is secret-bearing by policy."""

    upper_name = name.upper()
    if upper_name in _SENSITIVE_EXACT_NAMES:
        return True
    if upper_name.endswith(_SENSITIVE_SUFFIXES):
        return True
    return any(upper_name.startswith(prefix) for prefix in _SENSITIVE_PREFIXES)


def _safe_base_env(parent_source: Mapping[str, str]) -> dict[str, str]:
    env: dict[str, str] = {}
    for key in _SAFE_BASE_KEYS:
        value = parent_source.get(key)
        if value:
            env[key] = str(value)
    if "PATH" not in env:
        env["PATH"] = os.defpath
    if "HOME" not in env:
        env["HOME"] = str(os.getcwd())
    return env
