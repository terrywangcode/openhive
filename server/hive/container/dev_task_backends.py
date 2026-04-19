"""Sandbox coding backend adapter contract for dev tasks."""

from __future__ import annotations

import asyncio
import os
import subprocess
import time
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, Protocol

from packages.shared.api_types import JsonMap

from hive.container.dev_task_workspace import DevTaskWorkspaceLayout, DevTaskWorkspaceManager
from hive.recipes import BUILTIN_RECIPE_REGISTRY

BackendTaskState = Literal["queued", "running", "completed", "failed", "cancelled", "stale"]
ArtifactKind = Literal["patch", "changed_files", "command_log", "test_summary", "summary"]
_SENSITIVE_ENV_KEYS = frozenset({"DATABASE_URL", "DB_PASSWORD", "PGPASSWORD"})
_SENSITIVE_ENV_SUFFIXES = ("_API_KEY", "_PASSWORD", "_SECRET", "_TOKEN")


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
    recipe_id: str | None = None
    execution_profile_id: str | None = None
    source_workspace_path: str | None = None
    requested_workspace_path: str | None = None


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
    metadata: JsonMap = field(default_factory=dict)


class DevTaskBackendAdapter(Protocol):
    """Adapter contract for sandbox coding backends."""

    async def start(self, task_spec: DevTaskSpec) -> BackendRunHandle:
        """Start backend work for one dev task and return an opaque handle."""
        ...

    async def poll(self, run_handle: BackendRunHandle) -> BackendStatus:
        """Return the latest normalized status for one backend run."""
        ...

    async def cancel(self, run_handle: BackendRunHandle) -> None:
        """Cancel one backend run if it is still active."""
        ...

    async def collect(self, run_handle: BackendRunHandle) -> list[BackendArtifact]:
        """Return normalized artifact metadata for one backend run."""
        ...


@dataclass
class _CodexRunContext:
    handle: BackendRunHandle
    spec: DevTaskSpec
    layout: DevTaskWorkspaceLayout
    process: subprocess.Popen[str] | None
    started_monotonic: float
    timeout_seconds: int
    state: BackendTaskState = "queued"
    summary: str = ""
    error: str | None = None
    artifacts: list[BackendArtifact] = field(default_factory=list)
    finalized: bool = False


class CodexAdapter:
    """Subprocess-backed sandbox adapter for Codex CLI execution."""

    def __init__(
        self,
        *,
        workspace_manager: DevTaskWorkspaceManager | None = None,
        codex_bin: str = "codex",
        model: str = "qwen3-max",
        default_timeout_seconds: int = 1800,
        popen_factory=None,
        subprocess_runner=None,
        base_env: Mapping[str, str] | None = None,
    ) -> None:
        self._workspace_manager = workspace_manager or DevTaskWorkspaceManager()
        self._codex_bin = codex_bin
        self._model = model
        self._default_timeout_seconds = default_timeout_seconds
        self._popen_factory = popen_factory or subprocess.Popen
        self._subprocess_runner = subprocess_runner or subprocess.run
        self._base_env = _scrub_subprocess_env(base_env or os.environ)
        self._runs: dict[str, _CodexRunContext] = {}

    async def start(self, task_spec: DevTaskSpec) -> BackendRunHandle:
        layout = self._workspace_manager.prepare(task_spec)
        self._workspace_manager.ensure_paths_within_repo(layout, task_spec.target_paths)
        handle = BackendRunHandle(
            task_id=task_spec.task_id,
            backend=task_spec.backend,
            run_id=uuid.uuid4().hex,
            started_at=_utc_now(),
        )
        try:
            process = self._popen_factory(
                self._build_argv(layout),
                cwd=layout.repo,
                env=dict(self._base_env),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            state: BackendTaskState = "running"
            summary = "Codex process started."
            error = None
        except Exception as exc:
            process = None
            state = "failed"
            summary = "Codex failed to start."
            error = str(exc)

        self._runs[handle.run_id] = _CodexRunContext(
            handle=handle,
            spec=task_spec,
            layout=layout,
            process=process,
            started_monotonic=time.monotonic(),
            timeout_seconds=self._default_timeout_seconds,
            state=state,
            summary=summary,
            error=error,
            finalized=False,
        )
        if state == "failed":
            await self._finalize(handle.run_id)
        return handle

    async def poll(self, run_handle: BackendRunHandle) -> BackendStatus:
        context = self._runs.get(run_handle.run_id)
        if context is None:
            return BackendStatus(
                task_id=run_handle.task_id,
                backend=run_handle.backend,
                state="failed",
                summary="Unknown Codex run handle.",
                error="Unknown Codex run handle.",
            )

        if context.state in {"completed", "failed", "cancelled"}:
            if not context.finalized:
                await self._finalize(run_handle.run_id)
            return self._status_from_context(context)

        if context.process is None:
            context.state = "failed"
            await self._finalize(run_handle.run_id)
            return self._status_from_context(context)

        if time.monotonic() - context.started_monotonic > context.timeout_seconds:
            context.process.kill()
            context.state = "failed"
            context.summary = "Codex task timed out."
            context.error = "Timed out waiting for Codex to finish."
            await self._finalize(run_handle.run_id)
            return self._status_from_context(context)

        return_code = context.process.poll()
        if return_code is None:
            context.state = "running"
            context.summary = "Codex task is still running."
            return self._status_from_context(context)

        context.state = "completed" if return_code == 0 else "failed"
        context.summary = "Codex task completed successfully." if return_code == 0 else "Codex task failed."
        if return_code != 0:
            context.error = f"Codex exited with status {return_code}."
        await self._finalize(run_handle.run_id)
        return self._status_from_context(context)

    async def cancel(self, run_handle: BackendRunHandle) -> None:
        context = self._runs.get(run_handle.run_id)
        if context is None or context.state in {"completed", "failed", "cancelled"}:
            return
        if context.process is not None and context.process.poll() is None:
            context.process.terminate()
        context.state = "cancelled"
        context.summary = "Codex task cancelled."
        await self._finalize(run_handle.run_id)

    async def collect(self, run_handle: BackendRunHandle) -> list[BackendArtifact]:
        context = self._runs.get(run_handle.run_id)
        if context is None:
            return []
        if not context.finalized:
            await self._finalize(run_handle.run_id)
        return list(context.artifacts)

    def _build_argv(self, layout: DevTaskWorkspaceLayout) -> list[str]:
        return [
            self._codex_bin,
            "exec",
            "--model",
            self._model,
            "--sandbox",
            "danger-full-access",
            "--cd",
            str(layout.repo),
            layout.prompt_file.read_text(encoding="utf-8"),
        ]

    async def _finalize(self, run_id: str) -> None:
        context = self._runs[run_id]
        if context.finalized:
            return

        stdout_text = ""
        stderr_text = ""
        if context.process is not None:
            stdout_text, stderr_text = await asyncio.to_thread(context.process.communicate)

        stdout_path = context.layout.logs / "codex.stdout.log"
        stderr_path = context.layout.logs / "codex.stderr.log"
        stdout_path.write_text(stdout_text or "", encoding="utf-8")
        stderr_path.write_text(stderr_text or "", encoding="utf-8")
        context.artifacts = self._collect_artifacts(context, stdout_path, stderr_path)
        self._workspace_manager.write_manifest(context.layout, context.artifacts)
        context.finalized = True

    def _collect_artifacts(
        self,
        context: _CodexRunContext,
        stdout_path: Path,
        stderr_path: Path,
    ) -> list[BackendArtifact]:
        artifacts: list[BackendArtifact] = []
        summary_path = context.layout.artifacts / "summary.txt"
        summary_text = context.summary
        if context.error:
            summary_text = f"{summary_text}\nError: {context.error}"
        summary_path.write_text(summary_text, encoding="utf-8")
        artifacts.append(
            BackendArtifact(
                task_id=context.spec.task_id,
                kind="summary",
                path=str(summary_path),
                summary=context.summary,
                metadata={"backend": context.spec.backend, "state": context.state},
            )
        )

        preview_artifact = _build_recipe_preview_artifact(
            task_spec=context.spec,
            artifact_root=context.layout.artifacts,
        )
        if preview_artifact is not None:
            artifacts.append(preview_artifact)

        artifacts.append(
            BackendArtifact(
                task_id=context.spec.task_id,
                kind="command_log",
                path=str(stdout_path),
                summary="Codex stdout log.",
                metadata={"stderr_path": str(stderr_path)},
            )
        )

        changed_files = self._git_output(context, ["diff", "--name-only", "--", *context.spec.target_paths])
        changed_files_path = context.layout.artifacts / "changed-files.txt"
        changed_files_path.write_text(changed_files, encoding="utf-8")
        artifacts.append(
            BackendArtifact(
                task_id=context.spec.task_id,
                kind="changed_files",
                path=str(changed_files_path),
                summary="Changed files collected from git diff.",
                metadata={
                    "files": [line for line in changed_files.splitlines() if line.strip()],
                },
            )
        )

        patch_text = self._git_output(context, ["diff", "--patch", "--", *context.spec.target_paths])
        if patch_text.strip():
            patch_path = context.layout.artifacts / "changes.patch"
            patch_path.write_text(patch_text, encoding="utf-8")
            artifacts.append(
                BackendArtifact(
                    task_id=context.spec.task_id,
                    kind="patch",
                    path=str(patch_path),
                    summary="Patch metadata collected from git diff.",
                    metadata={"bytes": len(patch_text.encode("utf-8"))},
                )
            )
        return artifacts

    def _git_output(self, context: _CodexRunContext, args: list[str]) -> str:
        try:
            completed = self._subprocess_runner(
                ["git", *args],
                cwd=context.layout.repo,
                capture_output=True,
                text=True,
                check=False,
            )
        except Exception:
            return ""
        if completed.returncode != 0:
            return ""
        return completed.stdout

    @staticmethod
    def _status_from_context(context: _CodexRunContext) -> BackendStatus:
        return BackendStatus(
            task_id=context.handle.task_id,
            backend=context.handle.backend,
            state=context.state,
            summary=context.summary,
            error=context.error,
        )


def _scrub_subprocess_env(source: Mapping[str, str]) -> dict[str, str]:
    env: dict[str, str] = {}
    for key, value in source.items():
        upper_key = key.upper()
        if upper_key in _SENSITIVE_ENV_KEYS:
            continue
        if upper_key.endswith(_SENSITIVE_ENV_SUFFIXES):
            continue
        env[key] = value
    return env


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

        if spec.workspace_path:
            task_root = Path(spec.workspace_path).resolve().parent / "artifacts"
        else:
            task_root = Path("/sandbox/tasks") / spec.task_id / "artifacts"
        changed_files = ", ".join(spec.target_paths) if spec.target_paths else "(none)"
        artifacts = [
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
        preview_artifact = _build_recipe_preview_artifact(task_spec=spec, artifact_root=task_root)
        if preview_artifact is not None:
            artifacts.append(preview_artifact)
        return artifacts


def _build_recipe_preview_artifact(
    *,
    task_spec: DevTaskSpec,
    artifact_root: Path,
) -> BackendArtifact | None:
    if not task_spec.recipe_id:
        return None
    recipe_spec = BUILTIN_RECIPE_REGISTRY.get(task_spec.recipe_id)
    if recipe_spec is None:
        return None

    preview = BUILTIN_RECIPE_REGISTRY.build_preview_artifact(
        task_spec.recipe_id,
        objective=task_spec.prompt,
        target_paths=task_spec.target_paths,
        acceptance_criteria=task_spec.acceptance_criteria,
    )
    preview_path = artifact_root / preview.relative_path
    preview_path.parent.mkdir(parents=True, exist_ok=True)
    preview_path.write_text(preview.content, encoding="utf-8")
    return BackendArtifact(
        task_id=task_spec.task_id,
        kind="summary",
        path=str(preview_path),
        summary=preview.summary,
        metadata={
            "recipe_id": task_spec.recipe_id,
            "execution_profile_id": task_spec.execution_profile_id,
            "preview": True,
            "lineage": {
                "task": {
                    "task_id": task_spec.task_id,
                    "project_id": task_spec.project_id,
                    "task_type": task_spec.task_type,
                    "requested_via_agent_id": task_spec.requested_via_agent_id,
                },
                "recipe": {
                    "recipe_id": task_spec.recipe_id,
                    "execution_profile_id": task_spec.execution_profile_id,
                    "capability_ids": list(recipe_spec.required_capability_ids),
                },
                "extensions": [],
                "capability_bundles": [],
            },
        },
    )
