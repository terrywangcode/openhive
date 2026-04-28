"""Restricted subprocess executor for Keeper project commands."""

from __future__ import annotations

import os
import shlex
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from hive.runtime.command_output import summarize_command_output
from hive.runtime.execution_classification import classify_command_execution
from hive.runtime.subprocess_env import build_subprocess_env
from hive.security.dev_task_network import (
    NetworkPolicyError,
    SandboxNetworkPolicy,
    load_allowlisted_domains,
)


class CommandExecutionError(ValueError):
    """Raised when a command request violates executor policy."""


@dataclass(frozen=True)
class CommandExecutionResult:
    """Normalized subprocess result for tool formatting and audit logging."""

    argv: list[str]
    cwd: Path
    exit_code: int
    stdout: str
    stderr: str
    duration_ms: int
    network_required: bool


@dataclass(frozen=True)
class ValidatedCommandRequest:
    """Validated command request ready for direct subprocess execution."""

    argv: list[str]
    cwd: Path
    network_required: bool


@dataclass(frozen=True)
class _CommandSpec:
    allowed_subcommands: frozenset[str] | None = None
    allowed_flags: frozenset[str] = frozenset()
    allow_package_args: bool = False
    allow_path_args: bool = False
    network_required_subcommands: frozenset[str] = frozenset()
    network_flag_values: frozenset[str] = frozenset()
    forbid_inline_code: bool = False


_DIRECTLY_BLOCKED_COMMANDS = frozenset(
    {
        "bash",
        "sh",
        "zsh",
        "fish",
        "rm",
        "sudo",
        "su",
        "shutdown",
        "reboot",
        "poweroff",
        "kill",
        "pkill",
        "killall",
        "curl",
        "wget",
        "ssh",
        "scp",
        "chmod",
        "chown",
        "mount",
        "umount",
        "dd",
    }
)

_COMMAND_SPECS: dict[str, _CommandSpec] = {
    "date": _CommandSpec(),
    "pip": _CommandSpec(
        allowed_subcommands=frozenset({"install"}),
        allowed_flags=frozenset(
            {
                "--index-url",
                "--extra-index-url",
                "--requirement",
                "-r",
                "--no-deps",
                "--upgrade",
                "--upgrade-strategy",
                "--no-cache-dir",
            }
        ),
        allow_package_args=True,
        allow_path_args=True,
        network_required_subcommands=frozenset({"install"}),
    ),
    "npm": _CommandSpec(
        allowed_subcommands=frozenset({"install", "ci", "test", "run"}),
        allowed_flags=frozenset(
            {
                "--ignore-scripts",
                "--prefer-offline",
                "--no-audit",
                "--registry",
                "--save-dev",
                "--save-exact",
                "--foreground-scripts",
            }
        ),
        allow_package_args=True,
        network_required_subcommands=frozenset({"install", "ci"}),
        network_flag_values=frozenset({"--registry"}),
    ),
    "pytest": _CommandSpec(
        allowed_flags=frozenset(
            {"-q", "-v", "-x", "--tb=short", "--maxfail=1", "--maxfail=2", "--maxfail=3"}
        ),
        allow_path_args=True,
    ),
    "python": _CommandSpec(
        allowed_subcommands=frozenset({"-m"}),
        allowed_flags=frozenset(),
        allow_package_args=True,
        allow_path_args=True,
        forbid_inline_code=True,
    ),
    "python3": _CommandSpec(
        allowed_subcommands=frozenset({"-m", "--version"}),
        allowed_flags=frozenset(),
        allow_package_args=True,
        allow_path_args=True,
        forbid_inline_code=True,
    ),
    "node": _CommandSpec(
        allowed_subcommands=None,
        allowed_flags=frozenset(),
        allow_path_args=True,
        forbid_inline_code=True,
    ),
}


def _is_safe_package_arg(value: str) -> bool:
    allowed_chars = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-._[]<>=!~:@/")
    return bool(value) and all(char in allowed_chars for char in value)


class ControlledCommandExecutor:
    """Allowlist-based subprocess executor with no shell access."""

    def __init__(
        self,
        project_root: Path,
        *,
        network_mode: str = "disabled",
        output_limit: int = 4000,
    ) -> None:
        self._project_root = project_root.resolve()
        self._network_policy = SandboxNetworkPolicy.from_mode(
            network_mode,
            allowlisted_domains=load_allowlisted_domains(),
        )
        self._output_limit = output_limit

    def execute(
        self,
        *,
        command: str,
        args: list[str] | None = None,
        workdir: str | None = None,
        timeout_seconds: int = 60,
    ) -> CommandExecutionResult:
        validated = self.validate(
            command=command,
            args=args,
            workdir=workdir,
            timeout_seconds=timeout_seconds,
        )
        start = time.monotonic()
        completed = subprocess.run(
            args=validated.argv,
            cwd=validated.cwd,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            shell=False,
            env=self._build_env(),
        )
        duration_ms = int((time.monotonic() - start) * 1000)
        return CommandExecutionResult(
            argv=validated.argv,
            cwd=validated.cwd,
            exit_code=completed.returncode,
            stdout=self._truncate(completed.stdout),
            stderr=self._truncate(completed.stderr),
            duration_ms=duration_ms,
            network_required=validated.network_required,
        )

    def validate(
        self,
        *,
        command: str,
        args: list[str] | None = None,
        workdir: str | None = None,
        timeout_seconds: int = 60,
    ) -> ValidatedCommandRequest:
        argv = [command, *(args or [])]
        if not argv:
            raise CommandExecutionError("A command is required.")

        self._validate_argv(argv)
        cwd = self._resolve_workdir(workdir)
        classification = classify_command_execution(
            argv,
            network_mode=self._network_policy.mode,
            timeout_seconds=timeout_seconds,
        )
        network_required = classification.network_required
        if network_required:
            self._validate_network_access(argv)
        return ValidatedCommandRequest(argv=argv, cwd=cwd, network_required=network_required)

    def _validate_argv(self, argv: list[str]) -> None:
        command_name = self._command_name(argv[0])
        if command_name in _DIRECTLY_BLOCKED_COMMANDS:
            raise CommandExecutionError(f"Command {command_name!r} is not allowed.")

        spec = _COMMAND_SPECS.get(command_name)
        if spec is None:
            raise CommandExecutionError(
                f"Command {command_name!r} is not allowlisted for Keeper project execution."
            )

        if spec.forbid_inline_code and any(arg in {"-c", "-e", "--eval"} for arg in argv[1:]):
            raise CommandExecutionError("Inline interpreter execution is not allowed.")

        subcommand = argv[1] if len(argv) > 1 else None
        if (
            spec.allowed_subcommands is not None
            and subcommand is not None
            and subcommand not in spec.allowed_subcommands
        ):
            raise CommandExecutionError(
                f"Unsupported {command_name} subcommand {subcommand!r}. Allowed: {sorted(spec.allowed_subcommands)}"
            )

        if self._is_python_pytest_invocation(command_name=command_name, argv=argv):
            self._validate_python_pytest_args(argv)
            return

        self._validate_args(spec, argv, command_name=command_name)

    @staticmethod
    def _is_python_pytest_invocation(*, command_name: str, argv: list[str]) -> bool:
        return command_name in {"python", "python3"} and len(argv) >= 3 and argv[1] == "-m" and argv[2] == "pytest"

    def _validate_python_pytest_args(self, argv: list[str]) -> None:
        # `python -m pytest` is the stable form inside CI virtualenvs where the
        # `pytest` console script is not guaranteed to be on PATH. Keep its
        # argument policy identical to direct `pytest` rather than opening a
        # broader Python flag surface.
        pytest_spec = _COMMAND_SPECS["pytest"]
        self._validate_args(pytest_spec, ["pytest", *argv[3:]], command_name="pytest")

    def _validate_args(self, spec: _CommandSpec, argv: list[str], *, command_name: str) -> None:
        skip_next = False
        for index, arg in enumerate(argv[1:], start=1):
            if skip_next:
                skip_next = False
                continue

            if index == 1 and spec.allowed_subcommands is not None and arg in spec.allowed_subcommands:
                continue

            if arg in {"-c", "-e", "--eval"}:
                raise CommandExecutionError("Inline interpreter execution is not allowed.")

            if arg in spec.allowed_flags:
                if arg in {
                    "--index-url",
                    "--extra-index-url",
                    "--requirement",
                    "-r",
                    "--upgrade-strategy",
                    "--registry",
                }:
                    if index + 1 >= len(argv):
                        raise CommandExecutionError(f"Flag {arg!r} requires a value.")
                    next_value = argv[index + 1]
                    if arg in {"--requirement", "-r"}:
                        self._validate_path_arg(next_value)
                    elif not _is_safe_package_arg(next_value):
                        raise CommandExecutionError(f"Unsafe flag value {next_value!r}.")
                    skip_next = True
                continue

            if arg.startswith("-"):
                raise CommandExecutionError(f"Flag {arg!r} is not allowed.")

            if spec.allow_path_args and self._looks_like_path(arg):
                self._validate_path_arg(arg)
                continue

            if spec.allow_package_args and _is_safe_package_arg(arg):
                continue

            if command_name != "date":
                raise CommandExecutionError(f"Argument {arg!r} is not allowed for this command.")

    def _resolve_workdir(self, workdir: str | None) -> Path:
        if not workdir or workdir == ".":
            return self._project_root
        resolved = (self._project_root / workdir).resolve()
        if resolved != self._project_root and self._project_root not in resolved.parents:
            raise CommandExecutionError("Requested workdir is outside the project workspace.")
        return resolved

    def _validate_path_arg(self, value: str) -> None:
        resolved = (self._project_root / value).resolve()
        if resolved != self._project_root and self._project_root not in resolved.parents:
            raise CommandExecutionError(f"Path argument {value!r} resolves outside the project workspace.")

    @staticmethod
    def _looks_like_path(value: str) -> bool:
        return "/" in value or value.startswith(".")

    def _validate_network_access(self, argv: list[str]) -> None:
        if self._network_policy.mode != "allowlisted":
            raise CommandExecutionError(
                "This command requires outbound network access, but network_mode is not allowlisted."
            )

        destinations = self._extract_network_destinations(argv)
        if not destinations:
            raise CommandExecutionError(
                "Networked package-install commands must declare an explicit allowlisted registry or index URL."
            )

        for destination in destinations:
            try:
                self._network_policy.validate_destination(destination)
            except NetworkPolicyError as exc:
                raise CommandExecutionError(str(exc)) from exc

    @staticmethod
    def _extract_network_destinations(argv: list[str]) -> list[str]:
        command_name = ControlledCommandExecutor._command_name(argv[0])
        spec = _COMMAND_SPECS[command_name]
        destinations: list[str] = []
        for index, arg in enumerate(argv[1:], start=1):
            if arg in spec.network_flag_values and index + 1 < len(argv):
                destinations.append(argv[index + 1])
            if command_name == "pip" and arg in {"--index-url", "--extra-index-url"} and index + 1 < len(argv):
                destinations.append(argv[index + 1])
        return destinations

    def _build_env(self) -> dict[str, str]:
        return build_subprocess_env(
            explicit_env={
                "HOME": str(self._project_root),
                "LANG": os.getenv("LANG", "C.UTF-8"),
                "LC_ALL": os.getenv("LC_ALL", "C.UTF-8"),
            },
            inherit_parent_env=False,
        ).env

    def _truncate(self, value: str) -> str:
        summary = summarize_command_output(
            run_id="project_command",
            state="completed",
            exit_code=0,
            stdout=value,
            stderr="",
            max_preview_chars=self._output_limit,
            edge_chars=max(self._output_limit // 2, 0),
        )
        return str(summary.stdout.preview).strip()

    @staticmethod
    def format_summary(result: CommandExecutionResult) -> str:
        argv_text = shlex.join(result.argv)
        status = "succeeded" if result.exit_code == 0 else "failed"
        lines = [
            f"Command {status}: `{argv_text}`",
            f"cwd: {result.cwd}",
            f"exit_code: {result.exit_code}",
            f"duration_ms: {result.duration_ms}",
        ]
        if result.stdout:
            lines.append(f"stdout:\n{result.stdout}")
        if result.stderr:
            lines.append(f"stderr:\n{result.stderr}")
        return "\n".join(lines)

    @staticmethod
    def _command_name(value: str) -> str:
        return Path(value).name
