"""Tests for shared command execution classification."""

from __future__ import annotations

from hive.runtime.execution_classification import classify_command_execution


def test_classifies_read_only_command() -> None:
    result = classify_command_execution(["date"], network_mode="disabled", timeout_seconds=60)

    assert result.execution_class == "sandbox_readonly"
    assert result.is_mutating is False
    assert result.network_required is False
    assert result.long_running is False


def test_classifies_networked_package_install() -> None:
    result = classify_command_execution(
        ["npm", "install", "--registry", "https://registry.npmjs.org"],
        network_mode="allowlisted",
        timeout_seconds=60,
    )

    assert result.execution_class == "sandbox_networked"
    assert result.is_mutating is True
    assert result.network_required is True
    assert result.long_running is False


def test_classifies_long_running_mutating_command() -> None:
    result = classify_command_execution(
        ["codex", "exec", "--task-file", "prompt.txt"],
        network_mode="disabled",
        timeout_seconds=1800,
    )

    assert result.execution_class == "sandbox_local"
    assert result.is_mutating is True
    assert result.network_required is False
    assert result.long_running is True
