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
class SandboxRelaySpec:
    """Task-scoped relay contract for a future relay-backed sandbox runtime."""

    project_id: str
    task_id: str
    allowed_models: list[str]
    backend: str = "sandbox-relay"
    max_requests: int = 200
    max_input_tokens: int = 400_000
    max_output_tokens: int = 100_000
    expires_in_seconds: int = 900

    def to_token_request(self) -> dict[str, object]:
        return {
            "task_id": self.task_id,
            "project_id": self.project_id,
            "backend": self.backend,
            "allowed_models": list(dict.fromkeys(self.allowed_models)),
            "max_requests": self.max_requests,
            "max_input_tokens": self.max_input_tokens,
            "max_output_tokens": self.max_output_tokens,
            "expires_in_seconds": self.expires_in_seconds,
        }


@dataclass(frozen=True)
class SandboxRelayBootstrap:
    """Short-lived bootstrap payload handed to one relay-capable sandbox task."""

    gateway_url: str
    relay_chat_url: str
    token: str
    expires_at: str
    task_id: str
    project_id: str
    backend: str
    allowed_models: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class CommandSpec:
    """Provider-neutral command execution request."""

    task_id: str
    command: list[str]
    cwd: str
    target_paths: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    secret_env_keys: list[str] = field(default_factory=list)
    timeout_seconds: int | None = None
    source_workspace_path: str | None = None
    requested_workspace_path: str | None = None
    prompt_text: str | None = None
    relay: SandboxRelaySpec | None = None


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
