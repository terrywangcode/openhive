"""Tests for sandbox policy translation."""

from __future__ import annotations

from hive.container.dev_task_backends import DevTaskSpec
from hive.sandbox.policy_adapter import PolicySandboxAdapter
from hive.sandbox.types import CommandSpec


def _task_spec(*, network_mode: str = "disabled") -> DevTaskSpec:
    return DevTaskSpec(
        task_id="task_1",
        project_id="proj_1",
        requested_by="pm_user",
        requested_via_agent_id="keeper:proj_1",
        backend="codex",
        task_type="modify_skill",
        network_mode=network_mode,
        workspace_path="/workspace/repo",
        recipe_id=None,
        execution_profile_id=None,
        target_paths=["server/hive/sandbox"],
        prompt="Implement the task.",
        acceptance_criteria=["Tests pass"],
    )


def test_policy_adapter_builds_restricted_profile_for_local_mutation() -> None:
    adapter = PolicySandboxAdapter(allowlisted_domains=("registry.npmjs.org",))
    profile = adapter.profile_for_task(
        _task_spec(network_mode="disabled"),
        CommandSpec(
            task_id="task_1",
            command=["codex", "exec", "--task-file", "prompt.txt"],
            cwd="/workspace/repo",
            target_paths=["server/hive/sandbox"],
            timeout_seconds=1800,
        ),
    )

    assert profile.mode == "restricted"
    assert profile.execution_class == "sandbox_local"
    assert profile.network_allowlist == []
    assert profile.writable_paths == ["/workspace/repo"]


def test_policy_adapter_builds_custom_profile_for_allowlisted_network() -> None:
    adapter = PolicySandboxAdapter(allowlisted_domains=("registry.npmjs.org",))
    profile = adapter.profile_for_task(
        _task_spec(network_mode="allowlisted"),
        CommandSpec(
            task_id="task_1",
            command=["npm", "install", "--registry", "https://registry.npmjs.org"],
            cwd="/workspace/repo",
            target_paths=["package.json"],
            timeout_seconds=60,
        ),
    )

    assert profile.mode == "custom"
    assert profile.execution_class == "sandbox_networked"
    assert profile.network_allowlist == ["registry.npmjs.org"]
    assert profile.readable_paths == ["/workspace/repo", "package.json"]


def test_policy_adapter_can_emit_unrestricted_profile() -> None:
    profile = PolicySandboxAdapter.unrestricted_profile(backend="codex")

    assert profile.mode == "none"
    assert profile.execution_class == "sandbox_local"
