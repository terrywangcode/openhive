"""Tests for sandbox dev-task backend adapter contract."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from hive.container.dev_task_backends import (
    BackendArtifact,
    BackendRunHandle,
    BackendStatus,
    CodexAdapter,
    DevTaskSpec,
    FakeDevTaskAdapter,
)
from hive.container.dev_task_workspace import DevTaskWorkspaceManager


def _task_spec(*, workspace_path: str | None = "/sandbox/tasks/task_1/repo") -> DevTaskSpec:
    return DevTaskSpec(
        task_id="task_1",
        project_id="proj_1",
        requested_by="pm_user",
        requested_via_agent_id="keeper:proj_1",
        backend="codex",
        task_type="modify_skill",
        network_mode="disabled",
        workspace_path=workspace_path,
        recipe_id=None,
        execution_profile_id=None,
        target_paths=["server/skills/demo"],
        prompt="Update the skill.",
        acceptance_criteria=["Tests pass"],
    )


async def test_fake_adapter_start_returns_run_handle():
    adapter = FakeDevTaskAdapter()

    handle = await adapter.start(_task_spec())

    assert isinstance(handle, BackendRunHandle)
    assert handle.task_id == "task_1"
    assert handle.backend == "codex"
    assert handle.run_id


async def test_fake_adapter_poll_advances_to_completed():
    adapter = FakeDevTaskAdapter()
    handle = await adapter.start(_task_spec())

    first = await adapter.poll(handle)
    second = await adapter.poll(handle)

    assert isinstance(first, BackendStatus)
    assert first.state == "running"
    assert second.state == "completed"


async def test_fake_adapter_cancel_marks_cancelled():
    adapter = FakeDevTaskAdapter()
    handle = await adapter.start(_task_spec())

    await adapter.cancel(handle)
    status = await adapter.poll(handle)

    assert status.state == "cancelled"


async def test_fake_adapter_collect_returns_normalized_artifacts():
    adapter = FakeDevTaskAdapter()
    handle = await adapter.start(_task_spec())

    artifacts = await adapter.collect(handle)

    assert len(artifacts) == 2
    assert all(isinstance(item, BackendArtifact) for item in artifacts)
    assert {item.kind for item in artifacts} == {"summary", "changed_files"}


async def test_fake_adapter_collect_generates_recipe_preview_artifact(tmp_path: Path):
    adapter = FakeDevTaskAdapter()
    handle = await adapter.start(
        DevTaskSpec(
            task_id="task_1",
            project_id="proj_1",
            requested_by="pm_user",
            requested_via_agent_id="keeper:proj_1",
            backend="codex",
            task_type="analysis",
            network_mode="disabled",
            workspace_path=str(tmp_path / "task_1" / "repo"),
            target_paths=["server/skills/demo"],
            prompt="Update the skill.",
            acceptance_criteria=["Tests pass"],
            recipe_id="recipe.tabular_analysis",
            execution_profile_id="profile.tabular_transform",
        )
    )

    artifacts = await adapter.collect(handle)

    preview_artifact = next(item for item in artifacts if item.metadata.get("preview") is True)
    assert preview_artifact.path.endswith("tabular-analysis-preview.md")
    assert preview_artifact.metadata["recipe_id"] == "recipe.tabular_analysis"
    assert preview_artifact.metadata["lineage"]["task"]["task_id"] == "task_1"
    assert preview_artifact.metadata["lineage"]["recipe"]["capability_ids"] == [
        "workspace.task.manage",
        "workspace.file.read",
        "workspace.file.write",
        "workspace.command.exec",
    ]


async def test_fake_adapter_collect_generates_presentation_recipe_preview_artifact(tmp_path: Path):
    adapter = FakeDevTaskAdapter()
    handle = await adapter.start(
        DevTaskSpec(
            task_id="task_1",
            project_id="proj_1",
            requested_by="pm_user",
            requested_via_agent_id="keeper:proj_1",
            backend="codex",
            task_type="build_presentation",
            network_mode="disabled",
            workspace_path=str(tmp_path / "task_1" / "repo"),
            target_paths=["deliverables/launch-review.pptx"],
            prompt="Create the launch review deck.",
            acceptance_criteria=["python scripts/validate_launch_deck.py exits 0"],
            recipe_id="recipe.presentation_authoring",
            execution_profile_id="profile.presentation_deck_builder",
        )
    )

    artifacts = await adapter.collect(handle)

    preview_artifact = next(item for item in artifacts if item.metadata.get("preview") is True)
    assert preview_artifact.path.endswith("presentation-authoring-preview.md")
    assert preview_artifact.metadata["recipe_id"] == "recipe.presentation_authoring"
    preview_content = Path(preview_artifact.path).read_text(encoding="utf-8")
    assert "deliverables/launch-review.pptx" in preview_content
    assert "validate_launch_deck.py" in preview_content


def test_status_and_artifact_models_have_expected_shape():
    status = BackendStatus(task_id="task_1", backend="codex", state="running", summary="Working")
    artifact = BackendArtifact(
        task_id="task_1",
        kind="summary",
        path="/sandbox/tasks/task_1/artifacts/summary.txt",
        summary="Done",
        metadata={"backend": "codex"},
    )

    assert status.task_id == "task_1"
    assert status.backend == "codex"
    assert status.state == "running"
    assert artifact.kind == "summary"
    assert artifact.metadata["backend"] == "codex"


class _FakeProcess:
    def __init__(self, *, returncode: int | None = None, stdout: str = "", stderr: str = "") -> None:
        self._returncode = returncode
        self._stdout = stdout
        self._stderr = stderr
        self.terminated = False
        self.killed = False

    def poll(self) -> int | None:
        return self._returncode

    def communicate(self) -> tuple[str, str]:
        return self._stdout, self._stderr

    def terminate(self) -> None:
        self.terminated = True
        self._returncode = -15

    def kill(self) -> None:
        self.killed = True
        self._returncode = -9


async def test_codex_adapter_start_creates_workspace_and_handle(tmp_path: Path):
    spec = _task_spec(workspace_path=str(tmp_path / "task_1" / "repo"))
    captured_args: list[object] = []

    def _popen(*args, **kwargs):
        del kwargs
        captured_args.extend(args)
        return _FakeProcess(returncode=None)

    adapter = CodexAdapter(
        workspace_manager=DevTaskWorkspaceManager(tasks_root=tmp_path),
        popen_factory=_popen,
    )

    handle = await adapter.start(spec)

    assert isinstance(handle, BackendRunHandle)
    task_root = tmp_path / "task_1"
    assert (task_root / "repo").exists()
    assert (task_root / "artifacts").exists()
    assert (task_root / "logs").exists()
    assert (task_root / "meta.json").exists()
    assert (task_root / "prompt.txt").read_text(encoding="utf-8") == "Update the skill."
    assert "--cd" in captured_args[0]
    assert "--cwd" not in captured_args[0]
    assert "--task-file" not in captured_args[0]
    assert "danger-full-access" in captured_args[0]
    assert captured_args[0][-1] == "Update the skill."


async def test_codex_adapter_scrubs_sensitive_env_before_launch(tmp_path: Path):
    spec = _task_spec(workspace_path=str(tmp_path / "task_1" / "repo"))
    captured_kwargs: dict[str, object] = {}

    def _popen(*args, **kwargs):
        del args
        captured_kwargs.update(kwargs)
        return _FakeProcess(returncode=None)

    adapter = CodexAdapter(
        workspace_manager=DevTaskWorkspaceManager(tasks_root=tmp_path),
        popen_factory=_popen,
        base_env={
            "PATH": os.environ.get("PATH", ""),
            "HOME": os.environ.get("HOME", ""),
            "OPENAI_API_KEY": "sk-should-not-pass",
            "FEISHU_APP_SECRET": "fs-should-not-pass",
            "HIVE_INTERNAL_SECRET": "relay-secret",
            "DATABASE_URL": "postgresql://user:pass@db/service",
        },
    )

    await adapter.start(spec)

    env = captured_kwargs["env"]
    assert isinstance(env, dict)
    assert env["PATH"] == os.environ.get("PATH", "")
    assert "OPENAI_API_KEY" not in env
    assert "FEISHU_APP_SECRET" not in env
    assert "HIVE_INTERNAL_SECRET" not in env
    assert "DATABASE_URL" not in env


async def test_codex_adapter_preserves_explicit_direct_env_allowlist(tmp_path: Path):
    spec = _task_spec(workspace_path=str(tmp_path / "task_1" / "repo"))
    captured_kwargs: dict[str, object] = {}

    def _popen(*args, **kwargs):
        del args
        captured_kwargs.update(kwargs)
        return _FakeProcess(returncode=None)

    adapter = CodexAdapter(
        workspace_manager=DevTaskWorkspaceManager(tasks_root=tmp_path),
        popen_factory=_popen,
        base_env={
            "PATH": os.environ.get("PATH", ""),
            "OPENAI_API_KEY": "sk-direct-env-secret",
            "HIVE_INTERNAL_SECRET": "relay-secret",
        },
        direct_env_allowlist=("OPENAI_API_KEY",),
    )

    await adapter.start(spec)

    env = captured_kwargs["env"]
    assert isinstance(env, dict)
    assert env["OPENAI_API_KEY"] == "sk-direct-env-secret"
    assert "HIVE_INTERNAL_SECRET" not in env


async def test_codex_adapter_artifacts_do_not_capture_scrubbed_secret_env(tmp_path: Path):
    spec = _task_spec(workspace_path=str(tmp_path / "task_1" / "repo"))
    git_outputs = [
        subprocess.CompletedProcess(args=["git"], returncode=0, stdout="", stderr=""),
        subprocess.CompletedProcess(args=["git"], returncode=0, stdout="", stderr=""),
    ]

    def _run(*args, **kwargs):
        del args, kwargs
        return git_outputs.pop(0)

    def _popen(*args, **kwargs):
        del args
        env = kwargs["env"]
        assert isinstance(env, dict)
        stdout = json.dumps({"env_keys": sorted(env), "env": env}, sort_keys=True)
        return _FakeProcess(returncode=0, stdout=stdout, stderr="")

    adapter = CodexAdapter(
        workspace_manager=DevTaskWorkspaceManager(tasks_root=tmp_path),
        popen_factory=_popen,
        subprocess_runner=_run,
        base_env={
            "PATH": os.environ.get("PATH", ""),
            "HOME": os.environ.get("HOME", ""),
            "OPENAI_API_KEY": "sk-should-not-appear",
            "FEISHU_APP_SECRET": "fs-should-not-appear",
            "HIVE_INTERNAL_SECRET": "relay-secret-should-not-appear",
            "DATABASE_URL": "postgresql://user:pass@db/service",
        },
    )

    handle = await adapter.start(spec)
    status = await adapter.poll(handle)

    assert status.state == "completed"
    stdout_log = (tmp_path / "task_1" / "logs" / "codex.stdout.log").read_text(encoding="utf-8")
    manifest_text = (tmp_path / "task_1" / "artifacts" / "manifest.json").read_text(encoding="utf-8")
    for secret in (
        "sk-should-not-appear",
        "fs-should-not-appear",
        "relay-secret-should-not-appear",
        "postgresql://user:pass@db/service",
    ):
        assert secret not in stdout_log
        assert secret not in manifest_text


async def test_codex_adapter_poll_completed_collects_artifacts(tmp_path: Path):
    spec = DevTaskSpec(
        task_id="task_1",
        project_id="proj_1",
        requested_by="pm_user",
        requested_via_agent_id="keeper:proj_1",
        backend="codex",
        task_type="build_site",
        network_mode="disabled",
        workspace_path=str(tmp_path / "task_1" / "repo"),
        recipe_id="recipe.web_dashboard_builder",
        execution_profile_id="profile.web_preview_build",
        target_paths=["server/skills/demo"],
        prompt="Update the skill.",
        acceptance_criteria=["Tests pass"],
    )
    process = _FakeProcess(returncode=0, stdout="done", stderr="")
    git_outputs = [
        subprocess.CompletedProcess(args=["git"], returncode=0, stdout="server/skills/demo/file.py\n", stderr=""),
        subprocess.CompletedProcess(args=["git"], returncode=0, stdout="diff --git a/file.py b/file.py\n", stderr=""),
    ]

    def _run(*args, **kwargs):
        return git_outputs.pop(0)

    adapter = CodexAdapter(
        workspace_manager=DevTaskWorkspaceManager(tasks_root=tmp_path),
        popen_factory=lambda *args, **kwargs: process,
        subprocess_runner=_run,
    )

    handle = await adapter.start(spec)
    status = await adapter.poll(handle)
    artifacts = await adapter.collect(handle)

    assert status.state == "completed"
    assert any(item.kind == "patch" for item in artifacts)
    assert any(item.kind == "changed_files" for item in artifacts)
    assert any(item.metadata.get("preview") is True for item in artifacts)
    assert (tmp_path / "task_1" / "artifacts" / "web-dashboard-preview.html").exists()
    assert (tmp_path / "task_1" / "artifacts" / "manifest.json").exists()


async def test_codex_adapter_cancel_marks_cancelled(tmp_path: Path):
    spec = _task_spec(workspace_path=str(tmp_path / "task_1" / "repo"))
    process = _FakeProcess(returncode=None)
    adapter = CodexAdapter(
        workspace_manager=DevTaskWorkspaceManager(tasks_root=tmp_path),
        popen_factory=lambda *args, **kwargs: process,
    )

    handle = await adapter.start(spec)
    await adapter.cancel(handle)
    status = await adapter.poll(handle)

    assert process.terminated
    assert status.state == "cancelled"


async def test_codex_adapter_handles_startup_failure(tmp_path: Path):
    spec = _task_spec(workspace_path=str(tmp_path / "task_1" / "repo"))

    def _raise(*args, **kwargs):
        raise OSError("codex missing")

    adapter = CodexAdapter(
        workspace_manager=DevTaskWorkspaceManager(tasks_root=tmp_path),
        popen_factory=_raise,
    )

    handle = await adapter.start(spec)
    status = await adapter.poll(handle)

    assert status.state == "failed"
    assert "failed to start" in status.summary.lower()


async def test_codex_adapter_times_out_running_process(tmp_path: Path):
    spec = _task_spec(workspace_path=str(tmp_path / "task_1" / "repo"))
    process = _FakeProcess(returncode=None)
    adapter = CodexAdapter(
        workspace_manager=DevTaskWorkspaceManager(tasks_root=tmp_path),
        popen_factory=lambda *args, **kwargs: process,
        default_timeout_seconds=1,
    )

    handle = await adapter.start(spec)
    context = adapter._runs[handle.run_id]
    context.started_monotonic -= 10
    status = await adapter.poll(handle)

    assert process.killed
    assert status.state == "failed"
    assert "timed out" in status.summary.lower()


async def test_codex_adapter_uses_task_runtime_budget(tmp_path: Path):
    base_spec = _task_spec(workspace_path=str(tmp_path / "task_1" / "repo"))
    spec = DevTaskSpec(
        task_id=base_spec.task_id,
        project_id=base_spec.project_id,
        requested_by=base_spec.requested_by,
        requested_via_agent_id=base_spec.requested_via_agent_id,
        backend=base_spec.backend,
        task_type=base_spec.task_type,
        network_mode=base_spec.network_mode,
        workspace_path=base_spec.workspace_path,
        target_paths=base_spec.target_paths,
        prompt=base_spec.prompt,
        acceptance_criteria=base_spec.acceptance_criteria,
        timeout_seconds=5,
    )
    process = _FakeProcess(returncode=None)
    adapter = CodexAdapter(
        workspace_manager=DevTaskWorkspaceManager(tasks_root=tmp_path),
        popen_factory=lambda *args, **kwargs: process,
        default_timeout_seconds=1800,
    )

    handle = await adapter.start(spec)
    context = adapter._runs[handle.run_id]

    assert context.timeout_seconds == 5
