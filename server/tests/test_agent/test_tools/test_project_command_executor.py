"""Tests for the restricted Keeper project command executor."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from hive.security.command_executor import CommandExecutionError, ControlledCommandExecutor
from hive.security.dev_task_network import NetworkPolicyError, SandboxNetworkPolicy, load_allowlisted_domains


def _executor(tmp_path: Path, *, network_mode: str = "disabled") -> ControlledCommandExecutor:
    project_root = tmp_path / "proj_a"
    project_root.mkdir(parents=True, exist_ok=True)
    return ControlledCommandExecutor(
        project_root=project_root,
        network_mode=network_mode,
    )


def test_rejects_shell_entrypoints(tmp_path: Path) -> None:
    executor = _executor(tmp_path)

    with pytest.raises(CommandExecutionError, match="not allowed"):
        executor.execute(command="bash", args=["-lc", "date"])


def test_rejects_interpreter_inline_code(tmp_path: Path) -> None:
    executor = _executor(tmp_path)

    with pytest.raises(CommandExecutionError, match="Inline interpreter execution"):
        executor.execute(command="python", args=["-c", "print('hi')"])


def test_rejects_network_command_when_network_disabled(tmp_path: Path) -> None:
    executor = _executor(tmp_path, network_mode="disabled")

    with pytest.raises(CommandExecutionError, match="requires outbound network access"):
        executor.execute(command="npm", args=["install"])


def test_rejects_workdir_outside_project_root(tmp_path: Path) -> None:
    executor = _executor(tmp_path)

    with pytest.raises(CommandExecutionError, match="outside the project workspace"):
        executor.execute(command="date", args=[], workdir="../outside")


def test_allows_date_command_and_truncates_output(tmp_path: Path) -> None:
    executor = _executor(tmp_path)

    completed = subprocess.CompletedProcess(
        args=["date"],
        returncode=0,
        stdout="2026-04-01T10:00:00Z\n",
        stderr="",
    )
    with patch("hive.security.command_executor.subprocess.run", return_value=completed) as mock_run:
        result = executor.execute(command="date", args=[])

    assert result.exit_code == 0
    assert "2026-04-01T10:00:00Z" in result.stdout
    mock_run.assert_called_once()


def test_project_command_executor_scrubs_env_and_sanitizes_output(tmp_path: Path) -> None:
    sentinel = "sk-openhive-sentinel-secret-1234567890"
    executor = _executor(tmp_path)
    completed = subprocess.CompletedProcess(
        args=["date"],
        returncode=1,
        stdout=f"token={sentinel}\n",
        stderr=f"secret={sentinel}\n",
    )
    with (
        patch.dict(
            os.environ,
            {
                "PATH": os.environ.get("PATH", ""),
                "OPENAI_API_KEY": sentinel,
                "HIVE_INTERNAL_SECRET": sentinel,
                "DATABASE_URL": f"postgresql://user:{sentinel}@db/service",
            },
        ),
        patch("hive.security.command_executor.subprocess.run", return_value=completed) as mock_run,
    ):
        result = executor.execute(command="date", args=[])

    rendered = ControlledCommandExecutor.format_summary(result)
    assert sentinel not in result.stdout
    assert sentinel not in result.stderr
    assert sentinel not in rendered
    env = mock_run.call_args.kwargs["env"]
    assert env["HOME"] == str(tmp_path / "proj_a")
    assert "OPENAI_API_KEY" not in env
    assert "HIVE_INTERNAL_SECRET" not in env
    assert "DATABASE_URL" not in env


def test_allows_npm_install_when_network_allowlisted(tmp_path: Path) -> None:
    executor = _executor(tmp_path, network_mode="allowlisted")

    completed = subprocess.CompletedProcess(
        args=["npm", "install", "--ignore-scripts", "--registry", "https://registry.npmjs.org"],
        returncode=0,
        stdout="added 1 package\n",
        stderr="",
    )
    with (
        patch.dict(os.environ, {"HIVE_SANDBOX_ALLOWLIST_DOMAINS": "registry.npmjs.org"}),
        patch("hive.security.command_executor.subprocess.run", return_value=completed) as mock_run,
    ):
        executor = _executor(tmp_path, network_mode="allowlisted")
        result = executor.execute(
            command="npm",
            args=["install", "--ignore-scripts", "--registry", "https://registry.npmjs.org"],
            workdir=".",
        )

    assert result.exit_code == 0
    called_argv = mock_run.call_args.kwargs["args"]
    assert called_argv == ["npm", "install", "--ignore-scripts", "--registry", "https://registry.npmjs.org"]


def test_rejects_unknown_npm_subcommand(tmp_path: Path) -> None:
    executor = _executor(tmp_path, network_mode="allowlisted")

    with pytest.raises(CommandExecutionError, match="Unsupported npm subcommand"):
        executor.execute(command="npm", args=["exec", "sh"])


def test_rejects_network_install_without_explicit_registry(tmp_path: Path) -> None:
    with patch.dict(os.environ, {"HIVE_SANDBOX_ALLOWLIST_DOMAINS": "registry.npmjs.org"}):
        executor = _executor(tmp_path, network_mode="allowlisted")

        with pytest.raises(CommandExecutionError, match="explicit allowlisted registry"):
            executor.execute(command="npm", args=["install"])


def test_rejects_non_allowlisted_registry(tmp_path: Path) -> None:
    with patch.dict(os.environ, {"HIVE_SANDBOX_ALLOWLIST_DOMAINS": "registry.npmjs.org"}):
        executor = _executor(tmp_path, network_mode="allowlisted")

        with pytest.raises(CommandExecutionError, match="not in the sandbox allowlist"):
            executor.execute(
                command="npm",
                args=["install", "--registry", "https://evil.example.com"],
            )


def test_rejects_vendor_api_egress_even_when_allowlisted(tmp_path: Path) -> None:
    with patch.dict(os.environ, {"HIVE_SANDBOX_ALLOWLIST_DOMAINS": "api.openai.com,registry.npmjs.org"}):
        executor = _executor(tmp_path, network_mode="allowlisted")

        with pytest.raises(CommandExecutionError, match="gateway relay"):
            executor.execute(
                command="pip",
                args=["install", "--index-url", "https://api.openai.com/v1"],
            )


def test_load_allowlisted_domains_from_env() -> None:
    with patch.dict(os.environ, {"HIVE_SANDBOX_ALLOWLIST_DOMAINS": "registry.npmjs.org, pypi.org "}):
        assert load_allowlisted_domains() == ("registry.npmjs.org", "pypi.org")


def test_sandbox_network_policy_rejects_disabled_destination() -> None:
    policy = SandboxNetworkPolicy.from_mode("disabled")

    with pytest.raises(NetworkPolicyError, match="disabled"):
        policy.validate_destination("https://registry.npmjs.org")
