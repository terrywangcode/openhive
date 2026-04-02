"""Sandbox coding backend adapter contract for dev tasks."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, Protocol

BackendTaskState = Literal["queued", "running", "completed", "failed", "cancelled"]
ArtifactKind = Literal["patch", "changed_files", "command_log", "test_summary", "summary"]


def _utc_now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


@dataclass(frozen=True)
class DevTaskSpec:
    """Normalized sandbox task spec passed into one coding backend."""

    task_id: str
    project_id: str
    requested_by: str
    requested_via_agent_id: str
    backend: str
    task_type: str
    network_mode: str
    workspace_path: str | None
    target_paths: list[str]
    prompt: str
    acceptance_criteria: list[str]


@dataclass(frozen=True)
class BackendRunHandle:
    """Opaque handle returned by one backend start call."""

    task_id: str
    backend: str
    run_id: str
    started_at: datetime


@dataclass(frozen=True)
class BackendStatus:
    """Normalized backend execution status."""

    task_id: str
    backend: str
    state: BackendTaskState
    summary: str = ""
    error: str | None = None
    updated_at: datetime = field(default_factory=_utc_now)


@dataclass(frozen=True)
class BackendArtifact:
    """Normalized backend artifact entry."""

    task_id: str
    kind: ArtifactKind
    path: str
    summary: str
    metadata: dict[str, object] = field(default_factory=dict)


class DevTaskBackendAdapter(Protocol):
    """Adapter contract for sandbox coding backends."""

    async def start(self, task_spec: DevTaskSpec) -> BackendRunHandle:
        """Start backend work for one dev task and return an opaque handle."""

    async def poll(self, run_handle: BackendRunHandle) -> BackendStatus:
        """Return the latest normalized status for one backend run."""

    async def cancel(self, run_handle: BackendRunHandle) -> None:
        """Cancel one backend run if it is still active."""

    async def collect(self, run_handle: BackendRunHandle) -> list[BackendArtifact]:
        """Return normalized artifact metadata for one backend run."""


class FakeDevTaskAdapter:
    """Deterministic in-memory adapter for contract tests and early wiring."""

    def __init__(self) -> None:
        self._states: dict[str, BackendTaskState] = {}
        self._specs: dict[str, DevTaskSpec] = {}
        self._poll_counts: dict[str, int] = {}

    async def start(self, task_spec: DevTaskSpec) -> BackendRunHandle:
        run_handle = BackendRunHandle(
            task_id=task_spec.task_id,
            backend=task_spec.backend,
            run_id=uuid.uuid4().hex,
            started_at=_utc_now(),
        )
        self._states[run_handle.run_id] = "queued"
        self._specs[run_handle.run_id] = task_spec
        self._poll_counts[run_handle.run_id] = 0
        return run_handle

    async def poll(self, run_handle: BackendRunHandle) -> BackendStatus:
        current = self._states.get(run_handle.run_id, "failed")
        if current in {"queued", "running"}:
            poll_count = self._poll_counts.get(run_handle.run_id, 0) + 1
            self._poll_counts[run_handle.run_id] = poll_count
            if poll_count == 1:
                current = "running"
            else:
                current = "completed"
            self._states[run_handle.run_id] = current
        return BackendStatus(
            task_id=run_handle.task_id,
            backend=run_handle.backend,
            state=current,
            summary=f"Fake adapter state: {current}",
            error=None if current != "failed" else "Unknown run handle",
        )

    async def cancel(self, run_handle: BackendRunHandle) -> None:
        self._states[run_handle.run_id] = "cancelled"

    async def collect(self, run_handle: BackendRunHandle) -> list[BackendArtifact]:
        spec = self._specs.get(run_handle.run_id)
        if spec is None:
            return []

        task_root = Path("/sandbox/tasks") / spec.task_id / "artifacts"
        changed_files = ", ".join(spec.target_paths) if spec.target_paths else "(none)"
        return [
            BackendArtifact(
                task_id=spec.task_id,
                kind="summary",
                path=str(task_root / "summary.txt"),
                summary="Fake adapter completed without invoking a real backend.",
                metadata={"backend": spec.backend},
            ),
            BackendArtifact(
                task_id=spec.task_id,
                kind="changed_files",
                path=str(task_root / "changed-files.json"),
                summary=f"Target paths: {changed_files}",
                metadata={"target_paths": list(spec.target_paths)},
            ),
        ]
