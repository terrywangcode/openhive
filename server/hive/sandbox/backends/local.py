"""Built-in local sandbox backend for development and fallback execution."""

from __future__ import annotations

import difflib
import json
import os
import shutil
import subprocess
import time
from dataclasses import asdict
from pathlib import Path
from typing import cast

from hive.container.dev_task_backends import DevTaskSpec
from hive.container.dev_task_workspace import DevTaskWorkspaceLayout, DevTaskWorkspaceManager
from hive.container.gateway_relay_client import GatewayRelayClient
from hive.sandbox.local_command_service import SandboxCommandLayout, SandboxLocalCommandService
from hive.sandbox.types import (
    ArtifactKind,
    ArtifactRef,
    CommandResult,
    CommandSpec,
    SandboxProfile,
    SandboxRelayBootstrap,
    SandboxTask,
    utc_now,
)
from hive.tracing import span

_DEFAULT_SANDBOX_ENV_KEYS = frozenset(
    {
        "ALL_PROXY",
        "HOME",
        "HTTPS_PROXY",
        "HTTP_PROXY",
        "LANG",
        "LC_ALL",
        "LC_CTYPE",
        "LOGNAME",
        "NO_PROXY",
        "PATH",
        "REQUESTS_CA_BUNDLE",
        "SHELL",
        "SSL_CERT_DIR",
        "SSL_CERT_FILE",
        "TEMP",
        "TMP",
        "TMPDIR",
        "TZ",
        "USER",
        "VIRTUAL_ENV",
    }
)
_SENSITIVE_ENV_KEYS = frozenset({"DATABASE_URL", "DB_PASSWORD", "PGPASSWORD"})
_SENSITIVE_ENV_SUFFIXES = ("_API_KEY", "_PASSWORD", "_SECRET", "_TOKEN")
_ARTIFACT_KINDS: tuple[ArtifactKind, ...] = ("patch", "changed_files", "command_log", "test_summary", "summary")


def _parse_relay_error(stderr: str) -> dict[str, str] | None:
    fields: dict[str, str] = {}
    for line in stderr.splitlines():
        key, separator, value = line.partition("=")
        if separator and key in {"relay_error_type", "relay_error_summary", "relay_retryable"}:
            normalized_key = key.removeprefix("relay_error_")
            if normalized_key == "relay_retryable":
                normalized_key = "retryable"
            fields[normalized_key] = value.strip()
    if "type" not in fields or "summary" not in fields:
        return None
    return fields


def _friendly_relay_summary(relay_error: dict[str, str]) -> str:
    if relay_error.get("type") == "timeout":
        return f"Work Run timed out while waiting for the LLM relay. {relay_error['summary']}"
    return f"Work Run failed while calling the LLM relay. {relay_error['summary']}"


def _relay_error_metadata(relay_error: dict[str, str]) -> dict[str, object]:
    return {
        "relay_error_type": relay_error.get("type", ""),
        "relay_error_summary": relay_error.get("summary", ""),
        "relay_retryable": relay_error.get("retryable") == "true",
    }


def _coerce_artifact_kind(value: object) -> ArtifactKind:
    if value not in _ARTIFACT_KINDS:
        raise ValueError(f"Unsupported sandbox artifact kind {value!r}.")
    return cast(ArtifactKind, value)


class LocalSandboxBackend:
    """Filesystem-backed local sandbox backend built on CommandRunner."""

    def __init__(
        self,
        *,
        workspace_manager: DevTaskWorkspaceManager | None = None,
        command_service: SandboxLocalCommandService | None = None,
        subprocess_runner=None,
        relay_client: GatewayRelayClient | None = None,
    ) -> None:
        self._workspace_manager = workspace_manager or DevTaskWorkspaceManager()
        self._command_service = command_service or SandboxLocalCommandService()
        self._subprocess_runner = subprocess_runner or subprocess.run
        self._relay_client = relay_client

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
            extra_env = await self._relay_bootstrap_env(layout=layout, command=command)
            public_env, secret_env = _build_sandbox_command_env(
                {**command.env, **extra_env},
                secret_env_keys=command.secret_env_keys,
            )
            status = await self._command_service.create_command(
                project_id=project_id,
                command=command.command,
                cwd=str(layout.repo),
                env=public_env,
                secret_env=secret_env,
                inherit_parent_env=False,
                timeout_seconds=command.timeout_seconds,
                network_mode=profile.network_mode,
                command_id=command.task_id,
                layout=self._command_layout(task_id=command.task_id, layout=layout),
            )
            return self._task_from_snapshot(
                task_id=command.task_id,
                layout=layout,
                status=status,
            )

    async def get_task(self, task_id: str) -> SandboxTask:
        async with span("sandbox.backend.get_task", agent_id=f"sandbox:{task_id}", task_id=task_id):
            layout = self._layout_for_task(task_id)
            status = await self._command_service.get_command(
                task_id,
                layout=self._command_layout(task_id=task_id, layout=layout),
            )
            if status is None:
                return self._missing_task(task_id=task_id, layout=layout)
            return self._task_from_snapshot(
                task_id=task_id,
                layout=layout,
                status=status,
            )

    async def cancel_task(self, task_id: str) -> None:
        async with span("sandbox.backend.cancel_task", agent_id=f"sandbox:{task_id}", task_id=task_id):
            layout = self._layout_for_task(task_id)
            await self._command_service.cancel_command(
                task_id,
                layout=self._command_layout(task_id=task_id, layout=layout),
            )

    async def get_result(self, task_id: str) -> CommandResult:
        async with span("sandbox.backend.get_result", agent_id=f"sandbox:{task_id}", task_id=task_id):
            layout = self._layout_for_task(task_id)
            status = await self._command_service.get_command(
                task_id,
                layout=self._command_layout(task_id=task_id, layout=layout),
            )
            logs = await self._command_service.get_logs(
                task_id,
                layout=self._command_layout(task_id=task_id, layout=layout),
            )
            artifact_ids = [artifact.artifact_id for artifact in await self.list_artifacts(task_id)]
            if status is None:
                return CommandResult(artifact_ids=artifact_ids)
            return CommandResult(
                exit_code=status.exit_code,
                stdout="" if logs is None else logs.stdout,
                stderr="" if logs is None else logs.stderr,
                duration_ms=status.duration_ms,
                timed_out=status.timed_out,
                interrupted=status.interrupted,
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
                        kind=_coerce_artifact_kind(item.get("kind")),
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
            DevTaskSpec(
                task_id=command.task_id,
                project_id=project_id,
                requested_by="sandbox-runtime",
                requested_via_agent_id="sandbox-runtime",
                backend=profile.backend,
                task_type="command",
                network_mode=profile.network_mode,
                workspace_path=command.cwd,
                recipe_id=None,
                execution_profile_id=None,
                target_paths=command.target_paths,
                prompt=command.prompt_text or " ".join(command.command),
                acceptance_criteria=[],
                execution_intent={},
                source_workspace_path=command.source_workspace_path,
                requested_workspace_path=command.requested_workspace_path,
            )
        )
        self._workspace_manager.seed_repo_from_source(layout, command.source_workspace_path)
        self._workspace_manager.ensure_workspace_is_not_task_storage(layout)
        self._workspace_manager.ensure_paths_within_repo(layout, command.target_paths)
        self._reset_attempt_artifacts(layout)
        self._snapshot_target_baseline(layout=layout, target_paths=command.target_paths)
        return layout

    def _layout_for_task(self, task_id: str) -> DevTaskWorkspaceLayout:
        return self._workspace_manager.resolve_task_layout(task_id)

    @staticmethod
    def _command_layout(*, task_id: str, layout: DevTaskWorkspaceLayout) -> SandboxCommandLayout:
        return SandboxCommandLayout(
            command_id=task_id,
            root=layout.root,
            meta_file=(layout.logs / "command.meta.json").resolve(),
            stdout_file=layout.command_stdout_file,
            stderr_file=layout.command_stderr_file,
            result_file=layout.command_result_file,
            pid_file=layout.command_pid_file,
            cancel_file=layout.command_cancel_file,
            timeout_file=layout.command_timeout_file,
        )

    @staticmethod
    def _reset_attempt_artifacts(layout: DevTaskWorkspaceLayout) -> None:
        """Ensure a resumed attempt cannot reuse stale review artifacts."""
        if layout.artifacts.exists():
            shutil.rmtree(layout.artifacts)
        layout.artifacts.mkdir(parents=True, exist_ok=True)
        layout.manifest_file.write_text("[]\n", encoding="utf-8")

    @staticmethod
    def _read_pid(path: Path) -> int | None:
        if not path.exists():
            return None
        try:
            return int(path.read_text(encoding="utf-8").strip())
        except ValueError:
            return None

    @staticmethod
    def _task_from_snapshot(
        *,
        task_id: str,
        layout: DevTaskWorkspaceLayout,
        status,
    ) -> SandboxTask:
        summary = "Command is still running."
        error = None
        if status.state == "completed":
            summary = "Command completed successfully."
        elif status.state == "cancelled":
            summary = "Command cancelled."
        elif status.state == "failed":
            summary = "Command failed."
            if status.timed_out:
                error = "Timed out waiting for command completion."
            elif layout.command_stderr_file.exists():
                stderr = layout.command_stderr_file.read_text(encoding="utf-8")
                relay_error = _parse_relay_error(stderr)
                if relay_error is not None:
                    error = relay_error["summary"]
                    summary = _friendly_relay_summary(relay_error)
                elif stderr:
                    error = stderr.splitlines()[-1][:300]
        return SandboxTask(
            task_id=task_id,
            backend="local",
            status=status.state,
            run_id=task_id,
            pid=status.pid,
            workspace_path=str(layout.repo),
            scratch_path=str(layout.scratch),
            artifact_root=str(layout.artifacts),
            log_root=str(layout.logs),
            summary=summary,
            error=error,
            created_at=status.started_at,
            updated_at=status.updated_at,
            last_heartbeat=status.updated_at,
        )

    @staticmethod
    def _missing_task(*, task_id: str, layout: DevTaskWorkspaceLayout) -> SandboxTask:
        now = utc_now()
        return SandboxTask(
            task_id=task_id,
            backend="local",
            status="failed",
            run_id=task_id,
            workspace_path=str(layout.repo),
            scratch_path=str(layout.scratch),
            artifact_root=str(layout.artifacts),
            log_root=str(layout.logs),
            summary="Command metadata not found.",
            error="Command metadata not found.",
            created_at=now,
            updated_at=now,
            last_heartbeat=now,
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
            self._wait_for_command_exit(layout.command_pid_file)
            target_paths = (
                layout.meta_file.exists()
                and json.loads(layout.meta_file.read_text(encoding="utf-8")).get(
                    "target_paths",
                    [],
                )
                or []
            )
            changed_files, patch_text = self._git_diff_outputs(
                layout.repo,
                layout=layout,
                target_paths=target_paths,
            )
            stderr = (
                layout.command_stderr_file.read_text(encoding="utf-8")
                if layout.command_stderr_file.exists()
                else ""
            )
            relay_error = _parse_relay_error(stderr)
            missing_targets = [str(item) for item in target_paths if not (layout.repo / str(item)).exists()]
            if relay_error is not None:
                summary_text = _friendly_relay_summary(relay_error)
            elif exit_code == 0 and missing_targets and not changed_files.strip() and not patch_text.strip():
                summary_text = "Command completed without generating target artifacts: " + ", ".join(
                    missing_targets
                )
            elif exit_code == 0 and not changed_files.strip() and not patch_text.strip():
                summary_text = "Command completed without generating a reviewable patch."
            elif exit_code != 0 and (changed_files.strip() or patch_text.strip()):
                summary_text = "Reviewable patch generated, but the command exited with an error."
            else:
                summary_text = "Command completed successfully." if exit_code == 0 else "Command failed."
            summary_path = layout.artifacts / "summary.txt"
            summary_path.write_text(summary_text, encoding="utf-8")
            artifacts: list[dict[str, object]] = [
                {
                    "task_id": task_id,
                    "kind": "summary",
                    "path": str(summary_path),
                    "summary": summary_text,
                    "metadata": {
                        "exit_code": exit_code,
                        **(_relay_error_metadata(relay_error) if relay_error is not None else {}),
                    },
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

    def _git_diff_outputs(
        self,
        cwd: Path,
        *,
        layout: DevTaskWorkspaceLayout,
        target_paths: list[str],
    ) -> tuple[str, str]:
        """Retry git diff collection briefly so artifacts include late-visible file changes."""
        repo_root = self._git_repo_root(cwd)
        if repo_root != cwd.resolve():
            return self._baseline_diff_outputs(layout=layout, target_paths=target_paths)
        changed_files = ""
        patch_text = ""
        for _ in range(5):
            changed_files = self._git_output(cwd, ["diff", "--name-only"])
            patch_text = self._git_output(cwd, ["diff", "--patch"])
            if changed_files.strip() or patch_text.strip():
                return changed_files, patch_text
            time.sleep(0.05)
        return self._baseline_diff_outputs(layout=layout, target_paths=target_paths)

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

    def _git_repo_root(self, cwd: Path) -> Path | None:
        try:
            completed = self._subprocess_runner(
                ["git", "rev-parse", "--show-toplevel"],
                cwd=cwd,
                capture_output=True,
                text=True,
                check=False,
            )
        except Exception:
            return None
        if completed.returncode != 0:
            return None
        repo_root = completed.stdout.strip()
        if not repo_root:
            return None
        return Path(repo_root).resolve()

    @staticmethod
    def _pid_exists(pid: int) -> bool:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        return True

    @staticmethod
    def _snapshot_target_baseline(*, layout: DevTaskWorkspaceLayout, target_paths: list[str]) -> None:
        if not target_paths:
            return
        baseline_root = (layout.scratch / "baseline").resolve()
        if baseline_root.exists():
            shutil.rmtree(baseline_root)
        baseline_root.mkdir(parents=True, exist_ok=True)
        for raw_target in target_paths:
            target = (layout.repo / raw_target).resolve()
            if not target.exists():
                continue
            relative_target = target.relative_to(layout.repo)
            destination = baseline_root / relative_target
            if target.is_dir():
                shutil.copytree(target, destination, dirs_exist_ok=True)
            else:
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(target, destination)

    def _baseline_diff_outputs(self, *, layout: DevTaskWorkspaceLayout, target_paths: list[str]) -> tuple[str, str]:
        if not target_paths:
            return "", ""
        baseline_root = (layout.scratch / "baseline").resolve()
        if not baseline_root.exists():
            return "", ""

        relative_paths: set[Path] = set()
        for raw_target in target_paths:
            relative_paths.update(
                self._collect_relative_target_files(root=layout.repo, target=raw_target)
                | self._collect_relative_target_files(root=baseline_root, target=raw_target)
            )

        changed_files: list[str] = []
        patch_chunks: list[str] = []
        for relative_path in sorted(relative_paths):
            current_path = layout.repo / relative_path
            baseline_path = baseline_root / relative_path
            before_bytes = baseline_path.read_bytes() if baseline_path.exists() else b""
            after_bytes = current_path.read_bytes() if current_path.exists() else b""
            if before_bytes == after_bytes:
                continue
            relative_str = str(relative_path)
            changed_files.append(relative_str)
            patch_chunks.append(f"diff --git a/{relative_str} b/{relative_str}\n")
            before = self._decode_text_lines(before_bytes)
            after = self._decode_text_lines(after_bytes)
            if before is None or after is None:
                patch_chunks.extend(
                    self._binary_diff_stub(
                        relative_path=relative_str,
                        before_exists=baseline_path.exists(),
                        after_exists=current_path.exists(),
                    )
                )
                continue
            patch_chunks.extend(
                difflib.unified_diff(
                    before,
                    after,
                    fromfile=f"a/{relative_str}" if baseline_path.exists() else "/dev/null",
                    tofile=f"b/{relative_str}" if current_path.exists() else "/dev/null",
                )
            )
        return "\n".join(changed_files) + ("\n" if changed_files else ""), "".join(patch_chunks)

    @staticmethod
    def _collect_relative_target_files(*, root: Path, target: str) -> set[Path]:
        target_path = (root / target).resolve()
        if not target_path.exists():
            return set()
        if target_path.is_file():
            return {target_path.relative_to(root)}
        return {path.relative_to(root) for path in target_path.rglob("*") if path.is_file()}

    @staticmethod
    def _decode_text_lines(payload: bytes) -> list[str] | None:
        if b"\x00" in payload:
            return None
        try:
            return payload.decode("utf-8").splitlines(keepends=True)
        except UnicodeDecodeError:
            return None

    @staticmethod
    def _binary_diff_stub(
        *,
        relative_path: str,
        before_exists: bool,
        after_exists: bool,
    ) -> list[str]:
        from_path = f"a/{relative_path}" if before_exists else "/dev/null"
        to_path = f"b/{relative_path}" if after_exists else "/dev/null"
        lines: list[str] = []
        if not before_exists and after_exists:
            lines.append("new file mode 100644\n")
        elif before_exists and not after_exists:
            lines.append("deleted file mode 100644\n")
        lines.append(f"Binary files {from_path} and {to_path} differ\n")
        return lines

    async def _relay_bootstrap_env(
        self,
        *,
        layout: DevTaskWorkspaceLayout,
        command: CommandSpec,
    ) -> dict[str, str]:
        if command.relay is None:
            return {}
        if self._relay_client is None:
            raise ValueError("Relay-backed sandbox command requested but no gateway relay client is configured.")

        issued = await self._relay_client.issue_task_token(command.relay.to_token_request())
        token = issued.get("token")
        expires_at = issued.get("expires_at")
        if not isinstance(token, str) or not token:
            raise RuntimeError("Gateway relay token issuance returned no token.")
        if not isinstance(expires_at, str) or not expires_at:
            raise RuntimeError("Gateway relay token issuance returned no expiry.")

        bootstrap = SandboxRelayBootstrap(
            gateway_url=self._relay_client.gateway_url,
            relay_chat_url=self._relay_client.relay_chat_url,
            token=token,
            expires_at=expires_at,
            task_id=command.relay.task_id,
            project_id=command.relay.project_id,
            backend=command.relay.backend,
            allowed_models=list(dict.fromkeys(command.relay.allowed_models)),
        )
        bootstrap_path = (layout.scratch / "relay-bootstrap.json").resolve()
        bootstrap_path.write_text(
            json.dumps(asdict(bootstrap), ensure_ascii=True, indent=2),
            encoding="utf-8",
        )
        return {
            "OPENHIVE_SANDBOX_RELAY_BOOTSTRAP": str(bootstrap_path),
            "OPENHIVE_SANDBOX_RELAY_BACKEND": command.relay.backend,
            "OPENHIVE_SANDBOX_RELAY_TASK_ID": command.relay.task_id,
        }


def _build_sandbox_command_env(
    extra_env: dict[str, str],
    *,
    secret_env_keys: list[str] | tuple[str, ...] = (),
) -> tuple[dict[str, str], dict[str, str]]:
    env = {key: value for key, value in os.environ.items() if key in _DEFAULT_SANDBOX_ENV_KEYS and value}
    secret_env: dict[str, str] = {}
    allowed_secret_keys = {str(key).upper() for key in secret_env_keys}
    for key, value in extra_env.items():
        upper_key = key.upper()
        if upper_key in allowed_secret_keys:
            secret_env[str(key)] = str(value)
            continue
        if upper_key in _SENSITIVE_ENV_KEYS:
            continue
        if upper_key.endswith(_SENSITIVE_ENV_SUFFIXES):
            continue
        env[str(key)] = str(value)
    return env, secret_env
