"""Tests for central subprocess env policy."""

from __future__ import annotations

import json

from hive.runtime.subprocess_env import (
    SubprocessEnvPolicy,
    build_subprocess_env,
    is_blocked_env_name,
    is_sensitive_env_name,
)


def test_subprocess_env_filters_parent_secret_names() -> None:
    parent_env = {
        "PATH": "/safe/bin",
        "HOME": "/tmp/openhive-home",
        "OPENAI_API_KEY": "sentinel-openai",
        "DATABASE_URL": "postgres://sentinel-db",
        "DASHBOARD_SESSION_SECRET": "sentinel-dashboard",
        "HIVE_INTERNAL_SECRET": "sentinel-internal",
        "FEISHU_APP_SECRET": "sentinel-feishu",
        "AWS_SECRET_ACCESS_KEY": "sentinel-aws",
        "OPENAI_BASE_URL": "https://provider.invalid",
        "SAFE_FEATURE_FLAG": "enabled",
    }

    result = build_subprocess_env(
        SubprocessEnvPolicy(inherit_parent_env=True),
        parent_env=parent_env,
    )

    assert result.env["PATH"] == "/safe/bin"
    assert result.env["HOME"] == "/tmp/openhive-home"
    assert result.env["SAFE_FEATURE_FLAG"] == "enabled"
    for key in [
        "OPENAI_API_KEY",
        "DATABASE_URL",
        "DASHBOARD_SESSION_SECRET",
        "HIVE_INTERNAL_SECRET",
        "FEISHU_APP_SECRET",
        "AWS_SECRET_ACCESS_KEY",
        "OPENAI_BASE_URL",
    ]:
        assert key not in result.env
        assert key in result.metadata.blocked_env_keys


def test_subprocess_env_explicit_allowlist_passes_only_named_secret_vars() -> None:
    parent_env = {
        "PATH": "/safe/bin",
        "OPENAI_API_KEY": "sentinel-openai",
        "ANTHROPIC_API_KEY": "sentinel-anthropic",
    }

    result = build_subprocess_env(
        SubprocessEnvPolicy(
            inherit_parent_env=True,
            explicit_env={"DATABASE_URL": "postgres://blocked", "SAFE_FLAG": "1"},
            secret_env={"HIVE_TASK_RELAY_TOKEN": "sentinel-task-token"},
            allowed_env_names=frozenset({"OPENAI_API_KEY", "HIVE_TASK_RELAY_TOKEN"}),
        ),
        parent_env=parent_env,
    )

    assert result.env["OPENAI_API_KEY"] == "sentinel-openai"
    assert result.env["HIVE_TASK_RELAY_TOKEN"] == "sentinel-task-token"
    assert result.env["SAFE_FLAG"] == "1"
    assert "ANTHROPIC_API_KEY" not in result.env
    assert "DATABASE_URL" not in result.env
    assert "ANTHROPIC_API_KEY" in result.metadata.blocked_env_keys
    assert "DATABASE_URL" in result.metadata.blocked_env_keys


def test_subprocess_env_minimal_safe_base_keeps_runtime_basics_only() -> None:
    parent_env = {
        "PATH": "/custom/bin",
        "HOME": "/tmp/runtime-home",
        "LANG": "en_US.UTF-8",
        "VIRTUAL_ENV": "/repo/server/.venv",
        "UNRELATED": "not-inherited",
        "OPENAI_API_KEY": "sentinel-openai",
    }

    result = build_subprocess_env(
        SubprocessEnvPolicy(inherit_parent_env=False),
        parent_env=parent_env,
    )

    assert result.env["PATH"] == "/custom/bin"
    assert result.env["HOME"] == "/tmp/runtime-home"
    assert result.env["LANG"] == "en_US.UTF-8"
    assert result.env["VIRTUAL_ENV"] == "/repo/server/.venv"
    assert "UNRELATED" not in result.env
    assert "OPENAI_API_KEY" not in result.env


def test_subprocess_env_metadata_contains_names_not_secret_values() -> None:
    sentinel_values = ["sentinel-openai", "sentinel-token"]
    result = build_subprocess_env(
        SubprocessEnvPolicy(
            inherit_parent_env=True,
            secret_env={"HIVE_TASK_RELAY_TOKEN": sentinel_values[1]},
        ),
        parent_env={"PATH": "/safe/bin", "OPENAI_API_KEY": sentinel_values[0]},
    )

    payload_text = json.dumps(result.metadata.to_event_payload(), sort_keys=True)
    assert "OPENAI_API_KEY" in payload_text
    assert "HIVE_TASK_RELAY_TOKEN" in payload_text
    for sentinel in sentinel_values:
        assert sentinel not in payload_text


def test_build_subprocess_env_keyword_api_scrubs_sensitive_parent_keys() -> None:
    result = build_subprocess_env(
        inherit_parent_env=True,
        base_env={
            "PATH": "/bin",
            "OPENAI_API_KEY": "sk-parent-secret",
            "DATABASE_URL": "postgresql://user:pass@db/service",
            "HIVE_INTERNAL_SECRET": "internal-secret",
            "SAFE_FLAG": "1",
        },
    )

    assert result.env["PATH"] == "/bin"
    assert result.env["SAFE_FLAG"] == "1"
    assert "OPENAI_API_KEY" not in result.env
    assert "DATABASE_URL" not in result.env
    assert "HIVE_INTERNAL_SECRET" not in result.env
    assert result.blocked_parent_keys == ("DATABASE_URL", "HIVE_INTERNAL_SECRET", "OPENAI_API_KEY")


def test_build_subprocess_env_keyword_api_preserves_safe_base_when_not_inheriting() -> None:
    result = build_subprocess_env(
        inherit_parent_env=False,
        explicit_env={"TMPDIR": "/workspace/tmp"},
        base_env={
            "PATH": "/bin",
            "HOME": "/home/operator",
            "OPENAI_API_KEY": "sk-parent-secret",
        },
    )

    assert result.env["PATH"] == "/bin"
    assert result.env["HOME"] == "/home/operator"
    assert result.env["TMPDIR"] == "/workspace/tmp"
    assert "OPENAI_API_KEY" not in result.env
    assert result.explicit_keys == ("TMPDIR",)


def test_secret_name_classifier_covers_required_categories() -> None:
    blocked = [
        "OPENAI_API_KEY",
        "DATABASE_URL",
        "DASHBOARD_SESSION_SECRET",
        "HIVE_INTERNAL_SECRET",
        "HIVE_TASK_RELAY_TOKEN",
        "FEISHU_APP_SECRET",
        "AWS_SECRET_ACCESS_KEY",
        "OPENAI_BASE_URL",
    ]
    assert all(is_blocked_env_name(name) for name in blocked)
    assert all(is_sensitive_env_name(name) for name in blocked)
    assert not is_blocked_env_name("PATH")
    assert not is_sensitive_env_name("PATH")
    assert not is_blocked_env_name("SAFE_FEATURE_FLAG")
