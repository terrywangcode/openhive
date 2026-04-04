"""Shared classification for subprocess-capable command execution."""

from __future__ import annotations

from dataclasses import dataclass

from hive.sandbox.types import ExecutionClass

_READ_ONLY_COMMANDS = frozenset({"date", "git", "pytest", "rg", "ls", "cat"})
_READ_ONLY_GIT_SUBCOMMANDS = frozenset({"diff", "log", "show", "status"})
_NETWORKED_COMMANDS = frozenset({"curl", "wget"})
_PACKAGE_NETWORK_SUBCOMMANDS = {
    "npm": frozenset({"install", "ci"}),
    "pip": frozenset({"install"}),
}
_LONG_RUNNING_COMMANDS = frozenset({"codex", "uvicorn"})


@dataclass(frozen=True)
class CommandExecutionClassification:
    """Normalized classification for one subprocess-capable command request."""

    execution_class: ExecutionClass
    is_mutating: bool
    network_required: bool
    long_running: bool


def classify_command_execution(
    argv: list[str],
    *,
    network_mode: str = "disabled",
    timeout_seconds: int | None = None,
) -> CommandExecutionClassification:
    """Classify one command execution for sandboxing, tracing, and policy use."""
    normalized = [str(item) for item in argv if str(item)]
    if not normalized:
        raise ValueError("Cannot classify an empty command.")

    command = normalized[0]
    subcommand = normalized[1] if len(normalized) > 1 else ""
    explicit_network = any("://" in item for item in normalized[1:])
    network_required = (
        command in _NETWORKED_COMMANDS
        or subcommand in _PACKAGE_NETWORK_SUBCOMMANDS.get(command, frozenset())
        or explicit_network
    )
    long_running = command in _LONG_RUNNING_COMMANDS or (timeout_seconds or 0) >= 300
    is_mutating = _is_mutating_command(command=command, subcommand=subcommand)

    if network_mode == "allowlisted" or network_required:
        execution_class: ExecutionClass = "sandbox_networked"
    elif not is_mutating:
        execution_class = "sandbox_readonly"
    else:
        execution_class = "sandbox_local"

    return CommandExecutionClassification(
        execution_class=execution_class,
        is_mutating=is_mutating,
        network_required=network_required,
        long_running=long_running,
    )


def _is_mutating_command(*, command: str, subcommand: str) -> bool:
    if command in _READ_ONLY_COMMANDS:
        if command != "git":
            return False
        return subcommand not in _READ_ONLY_GIT_SUBCOMMANDS
    return True
