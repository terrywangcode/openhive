"""Translate OpenHive task policy into sandbox runtime profiles."""

from __future__ import annotations

from dataclasses import dataclass

from hive.container.dev_task_backends import DevTaskSpec
from hive.runtime.execution_classification import classify_command_execution
from hive.sandbox.types import CommandSpec, SandboxProfile
from hive.security.dev_task_network import load_allowlisted_domains


@dataclass(frozen=True)
class PolicySandboxAdapter:
    """Central adapter from task policy to backend-facing sandbox profiles."""

    allowlisted_domains: tuple[str, ...] = ()

    @classmethod
    def from_env(cls) -> PolicySandboxAdapter:
        return cls(allowlisted_domains=load_allowlisted_domains())

    def profile_for_task(self, task_spec: DevTaskSpec, command: CommandSpec) -> SandboxProfile:
        classification = classify_command_execution(
            command.command,
            network_mode=task_spec.network_mode,
            timeout_seconds=command.timeout_seconds,
        )
        mode = "custom" if task_spec.network_mode == "allowlisted" else "restricted"
        return SandboxProfile(
            backend=task_spec.backend,
            network_mode=task_spec.network_mode,
            mode=mode,
            execution_class=classification.execution_class,
            readable_paths=[command.cwd, *command.target_paths],
            writable_paths=[command.cwd],
            network_allowlist=list(self.allowlisted_domains) if mode == "custom" else [],
            temp_dir_root="/tmp",
        )

    @staticmethod
    def unrestricted_profile(*, backend: str, network_mode: str = "disabled") -> SandboxProfile:
        return SandboxProfile(
            backend=backend,
            network_mode=network_mode,
            mode="none",
        )

    @staticmethod
    def restricted_profile(
        *,
        backend: str,
        network_mode: str = "disabled",
        readable_paths: list[str] | None = None,
        writable_paths: list[str] | None = None,
    ) -> SandboxProfile:
        return SandboxProfile(
            backend=backend,
            network_mode=network_mode,
            mode="restricted",
            readable_paths=list(readable_paths or []),
            writable_paths=list(writable_paths or []),
            temp_dir_root="/tmp",
        )

    @staticmethod
    def custom_profile(
        *,
        backend: str,
        network_mode: str,
        readable_paths: list[str] | None = None,
        writable_paths: list[str] | None = None,
        network_allowlist: list[str] | None = None,
        temp_dir_root: str | None = None,
    ) -> SandboxProfile:
        return SandboxProfile(
            backend=backend,
            network_mode=network_mode,
            mode="custom",
            readable_paths=list(readable_paths or []),
            writable_paths=list(writable_paths or []),
            network_allowlist=list(network_allowlist or []),
            temp_dir_root=temp_dir_root or "/tmp",
        )
