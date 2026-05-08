"""Sandbox task runtime backed by the persisted sandbox command service."""

from __future__ import annotations

from collections.abc import Mapping

from hive.container.dev_task_backends import BackendArtifact, BackendStatus, DevTaskSpec
from hive.sandbox.service import SandboxCommandService
from hive.sandbox.types import ArtifactRef, RuntimeEvent


class SandboxTaskRuntime:
    """Coordinate sandbox dev tasks through the persisted runtime service."""

    def __init__(self, *, service: SandboxCommandService) -> None:
        self._service = service

    async def start_task(self, task_spec: DevTaskSpec) -> BackendStatus:
        return await self._service.start_task(task_spec)

    async def resume_task(self, task_spec: DevTaskSpec) -> BackendStatus:
        return await self._service.resume_task(task_spec)

    async def poll_task(self, task_id: str) -> BackendStatus | None:
        return await self._service.poll_task(task_id)

    async def collect_artifacts(self, task_id: str) -> list[BackendArtifact]:
        return await self._service.collect_artifacts(task_id)

    async def cancel_task(self, task_id: str) -> None:
        await self._service.cancel_task(task_id)

    async def list_artifacts(self, task_id: str) -> list[ArtifactRef]:
        return await self._service.list_artifacts(task_id)

    async def read_artifact(self, task_id: str, artifact_id: str) -> bytes:
        return await self._service.read_artifact(task_id, artifact_id)

    async def list_runtime_events(self, task_id: str, *, after_sequence: int = 0) -> list[RuntimeEvent]:
        return await self._service.list_runtime_events(task_id, after_sequence=after_sequence)

    async def record_checkpoint(
        self,
        task_id: str,
        *,
        phase: str,
        phase_label: str,
        progress_percent: int | None = None,
        payload: Mapping[str, object] | None = None,
    ) -> RuntimeEvent | None:
        return await self._service.record_checkpoint(
            task_id,
            phase=phase,
            phase_label=phase_label,
            progress_percent=progress_percent,
            payload=payload,
        )
