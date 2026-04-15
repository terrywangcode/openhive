"""Shared sandbox runtime types."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal

ArtifactKind = Literal["patch", "changed_files", "command_log", "test_summary", "summary"]
SandboxTaskState = Literal["queued", "running", "completed", "failed", "cancelled", "stale"]
SandboxMode = Literal["none", "restricted", "custom"]
ExecutionClass = Literal["sandbox_local", "sandbox_readonly", "sandbox_networked"]
RuntimeEventKind = Literal["lifecycle", "stdout", "stderr", "artifact_ready"]


def utc_now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


@dataclass(frozen=True)
class SandboxProfile:
    """Execution policy envelope for one sandbox run."""

    backend: str
    network_mode: str
    mode: SandboxMode = "restricted"
    execution_class: ExecutionClass = "sandbox_local"
    readable_paths: list[str] = field(default_factory=list)
    writable_paths: list[str] = field(default_factory=list)
    network_allowlist: list[str] = field(default_factory=list)
    temp_dir_root: str | None = None


@dataclass(frozen=True)
class CommandSpec:
    """Provider-neutral command execution request."""

    task_id: str
    command: list[str]
    cwd: str
    target_paths: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    timeout_seconds: int | None = None
    source_workspace_path: str | None = None


@dataclass(frozen=True)
class SandboxTask:
    """Backend-visible status for one task."""

    task_id: str
    backend: str
    status: SandboxTaskState
    run_id: str | None = None
    pid: int | None = None
    workspace_path: str | None = None
    scratch_path: str | None = None
    artifact_root: str | None = None
    log_root: str | None = None
    summary: str = ""
    error: str | None = None
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)
    last_heartbeat: datetime | None = None


@dataclass(frozen=True)
class CommandResult:
    """Normalized result payload for one sandbox command."""

    exit_code: int | None = None
    stdout: str = ""
    stderr: str = ""
    duration_ms: int = 0
    timed_out: bool = False
    interrupted: bool = False
    artifact_ids: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ArtifactRef:
    """Normalized artifact metadata for one task."""

    artifact_id: str
    task_id: str
    kind: ArtifactKind
    path: str
    size_bytes: int
    summary: str | None = None
    metadata: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class RuntimeEvent:
    """Incremental runtime event for task lifecycle, logs, or artifacts."""

    sequence_no: int
    event_kind: RuntimeEventKind
    created_at: datetime
    payload: dict[str, object] = field(default_factory=dict)
