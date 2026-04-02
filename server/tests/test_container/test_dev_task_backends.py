"""Tests for sandbox dev-task backend adapter contract."""

from __future__ import annotations

from hive.container.dev_task_backends import (
    BackendArtifact,
    BackendRunHandle,
    BackendStatus,
    DevTaskSpec,
    FakeDevTaskAdapter,
)


def _task_spec() -> DevTaskSpec:
    return DevTaskSpec(
        task_id="task_1",
        project_id="proj_1",
        requested_by="pm_user",
        requested_via_agent_id="keeper:proj_1",
        backend="codex",
        task_type="modify_skill",
        network_mode="disabled",
        workspace_path="/sandbox/tasks/task_1/repo",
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
