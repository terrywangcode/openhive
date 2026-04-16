"""Provider-neutral sandbox backend contract."""

from __future__ import annotations

from typing import Protocol

from hive.sandbox.types import ArtifactRef, CommandResult, CommandSpec, SandboxProfile, SandboxTask


class SandboxBackend(Protocol):
    """Provider-neutral backend interface for sandbox task execution."""

    async def create_task(
        self,
        *,
        project_id: str,
        profile: SandboxProfile,
        command: CommandSpec,
    ) -> SandboxTask:
        """Start one sandbox task."""
        ...

    async def get_task(self, task_id: str) -> SandboxTask:
        """Return the latest task status."""
        ...

    async def cancel_task(self, task_id: str) -> None:
        """Cancel one active task if possible."""
        ...

    async def get_result(self, task_id: str) -> CommandResult:
        """Return structured execution output and metadata."""
        ...

    async def list_artifacts(self, task_id: str) -> list[ArtifactRef]:
        """List task artifacts."""
        ...

    async def read_artifact(self, artifact_id: str) -> bytes:
        """Read one artifact payload."""
        ...
