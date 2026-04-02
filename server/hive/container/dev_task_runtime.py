"""In-memory sandbox task runtime that binds dev tasks to backend adapters."""

from __future__ import annotations

from dataclasses import dataclass

from hive.container.dev_task_backends import (
    BackendArtifact,
    BackendStatus,
    CodexAdapter,
    DevTaskBackendAdapter,
    DevTaskSpec,
)


@dataclass(frozen=True)
class _TaskBinding:
    adapter: DevTaskBackendAdapter
    handle: object


class SandboxTaskRuntime:
    """Coordinate active sandbox dev tasks with backend adapters."""

    def __init__(self, *, adapters: dict[str, DevTaskBackendAdapter] | None = None) -> None:
        self._adapters = adapters or {"codex": CodexAdapter()}
        self._bindings: dict[str, _TaskBinding] = {}

    async def start_task(self, task_spec: DevTaskSpec) -> BackendStatus:
        adapter = self._adapters.get(task_spec.backend)
        if adapter is None:
            return BackendStatus(
                task_id=task_spec.task_id,
                backend=task_spec.backend,
                state="failed",
                summary=f"Unsupported backend {task_spec.backend!r}.",
                error=f"Unsupported backend {task_spec.backend!r}.",
            )
        handle = await adapter.start(task_spec)
        self._bindings[task_spec.task_id] = _TaskBinding(adapter=adapter, handle=handle)
        return await adapter.poll(handle)

    async def poll_task(self, task_id: str) -> BackendStatus | None:
        binding = self._bindings.get(task_id)
        if binding is None:
            return None
        return await binding.adapter.poll(binding.handle)

    async def collect_artifacts(self, task_id: str) -> list[BackendArtifact]:
        binding = self._bindings.get(task_id)
        if binding is None:
            return []
        return await binding.adapter.collect(binding.handle)
