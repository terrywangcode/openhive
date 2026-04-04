"""Built-in local sandbox backend for development and fallback execution."""

from __future__ import annotations

import json
import os
import subprocess
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from hive.container.dev_task_workspace import DevTaskWorkspaceLayout, DevTaskWorkspaceManager
from hive.runtime.command_runner import CommandRunHandle, CommandRunner, CommandRunSnapshot, CommandRunSpec
from hive.sandbox.types import ArtifactRef, CommandResult, CommandSpec, SandboxProfile, SandboxTask, utc_now
from hive.tracing import span


@dataclass(frozen=True)
class _WorkspaceSpec:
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


class LocalSandboxBackend:
    """Filesystem-backed local sandbox backend built on CommandRunner."""

    def __init__(
        self,
        *,
        workspace_manager: DevTaskWorkspaceManager | None = None,
        command_runner: CommandRunner | None = None,
        subprocess_runner=None,
    ) -> None:
        self._workspace_manager = workspace_manager or DevTaskWorkspaceManager()
        self._command_runner = command_runner or CommandRunner()
        self._subprocess_runner = subprocess_runner or subprocess.run
        self._handles: dict[str, CommandRunHandle] = {}

    async def create_task(
        self,
        *,
        project_id: str,
        profile: SandboxProfile,
        command: CommandSpec,
    ) -> SandboxTask:
        async with span(
            "sandbox.backend.create_task",
            project_id=project_id,
            agent_id=f"sandbox:{command.task_id}",
            task_id=command.task_id,
            backend=profile.backend,
        ):
            layout = self._prepare_layout(project_id=project_id, profile=profile, command=command)
            handle = await self._command_runner.start(
                CommandRunSpec(
                    command=command.command,
                    cwd=command.cwd,
                    stdout_path=str(layout.command_stdout_file),
                    stderr_path=str(layout.command_stderr_file),
                    result_path=str(layout.command_result_file),
                    pid_path=str(layout.command_pid_file),
                    cancel_path=str(layout.command_cancel_file),
                    timeout_path=str(layout.command_timeout_file),
                    timeout_seconds=command.timeout_seconds,
                    env=command.env,
                )
            )
            self._handles[command.task_id] = handle
            snapshot = await self._command_runner.snapshot(handle, started_at=self._started_at_from_layout(layout))
            return self._task_from_snapshot(
                task_id=command.task_id,
                layout=layout,
                snapshot=snapshot,
                run_id=handle.run_id,
            )

    async def get_task(self, task_id: str) -> SandboxTask:
        async with span("sandbox.backend.get_task", agent_id=f"sandbox:{task_id}", task_id=task_id):
            layout = self._layout_for_task(task_id)
            handle = self._handle_for_task(task_id, layout)
            snapshot = await self._command_runner.snapshot(handle, started_at=self._started_at_from_layout(layout))
            return self._task_from_snapshot(
                task_id=task_id,
                layout=layout,
                snapshot=snapshot,
                run_id=handle.run_id,
            )

    async def cancel_task(self, task_id: str) -> None:
        async with span("sandbox.backend.cancel_task", agent_id=f"sandbox:{task_id}", task_id=task_id):
            layout = self._layout_for_task(task_id)
            handle = self._handle_for_task(task_id, layout)
            await self._command_runner.cancel(handle)

    async def get_result(self, task_id: str) -> CommandResult:
        async with span("sandbox.backend.get_result", agent_id=f"sandbox:{task_id}", task_id=task_id):
            layout = self._layout_for_task(task_id)
            handle = self._handle_for_task(task_id, layout)
            snapshot = await self._command_runner.snapshot(handle, started_at=self._started_at_from_layout(layout))
            artifact_ids = [artifact.artifact_id for artifact in await self.list_artifacts(task_id)]
            return CommandResult(
                exit_code=snapshot.exit_code,
                stdout=snapshot.stdout,
                stderr=snapshot.stderr,
                duration_ms=snapshot.duration_ms,
                timed_out=snapshot.timed_out,
                interrupted=snapshot.interrupted,
                artifact_ids=artifact_ids,
            )

    async def list_artifacts(self, task_id: str) -> list[ArtifactRef]:
        async with span("sandbox.backend.list_artifacts", agent_id=f"sandbox:{task_id}", task_id=task_id):
            layout = self._layout_for_task(task_id)
            await self._ensure_artifacts(task_id=task_id, layout=layout)
            if not layout.manifest_file.exists():
                return []
            raw_items = json.loads(layout.manifest_file.read_text(encoding="utf-8"))
            artifacts: list[ArtifactRef] = []
            for item in raw_items:
                path = Path(str(item["path"]))
                artifacts.append(
                    ArtifactRef(
                        artifact_id=str(item["path"]),
                        task_id=str(item["task_id"]),
                        kind=str(item["kind"]),
                        path=str(item["path"]),
                        size_bytes=path.stat().st_size if path.exists() else 0,
                        summary=str(item.get("summary") or ""),
                        metadata=dict(item.get("metadata") or {}),
                    )
                )
            return artifacts

    async def read_artifact(self, artifact_id: str) -> bytes:
        async with span("sandbox.backend.read_artifact", artifact_id=artifact_id):
            return Path(artifact_id).read_bytes()

    def _prepare_layout(
        self,
        *,
        project_id: str,
        profile: SandboxProfile,
        command: CommandSpec,
    ) -> DevTaskWorkspaceLayout:
        layout = self._workspace_manager.prepare(
            _WorkspaceSpec(
                task_id=command.task_id,
                project_id=project_id,
                requested_by="sandbox-runtime",
                requested_via_agent_id="sandbox-runtime",
                backend=profile.backend,
                task_type="command",
                network_mode=profile.network_mode,
                workspace_path=command.cwd,
                target_paths=command.target_paths,
                prompt=" ".join(command.command),
                acceptance_criteria=[],
            )
        )
        self._workspace_manager.ensure_workspace_is_not_task_storage(layout)
        self._workspace_manager.ensure_paths_within_repo(layout, command.target_paths)
        return layout

    def _layout_for_task(self, task_id: str) -> DevTaskWorkspaceLayout:
        return self._workspace_manager.resolve_task_layout(task_id)

    def _handle_for_task(self, task_id: str, layout: DevTaskWorkspaceLayout) -> CommandRunHandle:
        cached = self._handles.get(task_id)
        if cached is not None:
            return cached
        handle = CommandRunHandle(
            run_id=task_id,
            pid=self._read_pid(layout.command_pid_file),
            command=[],
            cwd=str(layout.repo),
            stdout_path=str(layout.command_stdout_file),
            stderr_path=str(layout.command_stderr_file),
            result_path=str(layout.command_result_file),
            pid_path=str(layout.command_pid_file),
            cancel_path=str(layout.command_cancel_file),
            timeout_path=str(layout.command_timeout_file),
            started_at=self._started_at_from_layout(layout),
        )
        self._handles[task_id] = handle
        return handle

    @staticmethod
    def _read_pid(path: Path) -> int | None:
        if not path.exists():
            return None
        try:
            return int(path.read_text(encoding="utf-8").strip())
        except ValueError:
            return None

    @staticmethod
    def _started_at_from_layout(layout: DevTaskWorkspaceLayout) -> datetime:
        if not layout.meta_file.exists():
            return utc_now()
        try:
            payload = json.loads(layout.meta_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return utc_now()
        prepared_at = payload.get("prepared_at")
        if not isinstance(prepared_at, str):
            return utc_now()
        try:
            return datetime.fromisoformat(prepared_at)
        except ValueError:
            return utc_now()

    @staticmethod
    def _task_from_snapshot(
        *,
        task_id: str,
        layout: DevTaskWorkspaceLayout,
        snapshot: CommandRunSnapshot,
        run_id: str,
    ) -> SandboxTask:
        summary = "Command is still running."
        error = None
        if snapshot.state == "completed":
            summary = "Command completed successfully."
        elif snapshot.state == "cancelled":
            summary = "Command cancelled."
        elif snapshot.state == "failed":
            summary = "Command failed."
            if snapshot.timed_out:
                error = "Timed out waiting for command completion."
            elif snapshot.stderr:
                error = snapshot.stderr.splitlines()[-1][:300]
        return SandboxTask(
            task_id=task_id,
            backend="local",
            status=snapshot.state,
            run_id=run_id,
            pid=snapshot.pid,
            workspace_path=str(layout.repo),
            scratch_path=str(layout.scratch),
            artifact_root=str(layout.artifacts),
            log_root=str(layout.logs),
            summary=summary,
            error=error,
            created_at=snapshot.started_at,
            updated_at=snapshot.updated_at,
            last_heartbeat=snapshot.updated_at,
        )

    async def _ensure_artifacts(self, *, task_id: str, layout: DevTaskWorkspaceLayout) -> None:
        def _collect() -> None:
            if layout.manifest_file.exists():
                try:
                    existing = json.loads(layout.manifest_file.read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    existing = []
                if existing:
                    return

            result_payload: dict[str, object] = {}
            if layout.command_result_file.exists():
                try:
                    result_payload = json.loads(layout.command_result_file.read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    result_payload = {}
            exit_code = result_payload.get("exit_code")
            summary_text = "Command completed successfully." if exit_code == 0 else "Command failed."
            summary_path = layout.artifacts / "summary.txt"
            summary_path.write_text(summary_text, encoding="utf-8")
            artifacts: list[dict[str, object]] = [
                {
                    "task_id": task_id,
                    "kind": "summary",
                    "path": str(summary_path),
                    "summary": summary_text,
                    "metadata": {"exit_code": exit_code},
                }
            ]
            if layout.command_stdout_file.exists():
                artifacts.append(
                    {
                        "task_id": task_id,
                        "kind": "command_log",
                        "path": str(layout.command_stdout_file),
                        "summary": "Command stdout log.",
                        "metadata": {"stderr_path": str(layout.command_stderr_file)},
                    }
                )
            self._wait_for_command_exit(layout.command_pid_file)
            changed_files, patch_text = self._git_diff_outputs(layout.repo)
            changed_files_path = layout.artifacts / "changed-files.txt"
            changed_files_path.write_text(changed_files, encoding="utf-8")
            artifacts.append(
                {
                    "task_id": task_id,
                    "kind": "changed_files",
                    "path": str(changed_files_path),
                    "summary": "Changed files collected from git diff.",
                    "metadata": {"files": [line for line in changed_files.splitlines() if line.strip()]},
                }
            )
            if patch_text.strip():
                patch_path = layout.artifacts / "changes.patch"
                patch_path.write_text(patch_text, encoding="utf-8")
                artifacts.append(
                    {
                        "task_id": task_id,
                        "kind": "patch",
                        "path": str(patch_path),
                        "summary": "Patch metadata collected from git diff.",
                        "metadata": {"bytes": len(patch_text.encode("utf-8"))},
                    }
                )
            layout.manifest_file.write_text(json.dumps(artifacts, ensure_ascii=True, indent=2), encoding="utf-8")

        async with span("sandbox.backend.ensure_artifacts", agent_id=f"sandbox:{task_id}", task_id=task_id):
            _collect()

    def _git_diff_outputs(self, cwd: Path) -> tuple[str, str]:
        """Retry git diff collection briefly so artifacts include late-visible file changes."""
        changed_files = ""
        patch_text = ""
        for _ in range(5):
            changed_files = self._git_output(cwd, ["diff", "--name-only"])
            patch_text = self._git_output(cwd, ["diff", "--patch"])
            if changed_files.strip() or patch_text.strip():
                return changed_files, patch_text
            time.sleep(0.05)
        return changed_files, patch_text

    def _wait_for_command_exit(self, pid_path: Path) -> None:
        pid = self._read_pid(pid_path)
        if pid is None:
            return
        for _ in range(20):
            if not self._pid_exists(pid):
                return
            time.sleep(0.05)

    def _git_output(self, cwd: Path, args: list[str]) -> str:
        try:
            completed = self._subprocess_runner(
                ["git", *args],
                cwd=cwd,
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
    def _pid_exists(pid: int) -> bool:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        return True
