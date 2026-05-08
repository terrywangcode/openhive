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


def _research_task_spec() -> DevTaskSpec:
    task_spec = _task_spec(network_mode="allowlisted")
    return DevTaskSpec(
        task_id=task_spec.task_id,
        project_id=task_spec.project_id,
        requested_by=task_spec.requested_by,
        requested_via_agent_id=task_spec.requested_via_agent_id,
        backend=task_spec.backend,
        task_type=task_spec.task_type,
        network_mode=task_spec.network_mode,
        workspace_path=task_spec.workspace_path,
        recipe_id=task_spec.recipe_id,
        execution_profile_id=task_spec.execution_profile_id,
        target_paths=task_spec.target_paths,
        prompt=task_spec.prompt,
        acceptance_criteria=task_spec.acceptance_criteria,
        execution_intent={
            "research_policy": {
                "mode": "governed_web_research",
                "allowed_domains": ["docs.openclaw.ai", "unapproved.example"],
            }
        },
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


def test_policy_adapter_narrows_allowlist_to_declared_research_domains() -> None:
    adapter = PolicySandboxAdapter(allowlisted_domains=("openclaw.ai", "registry.npmjs.org"))
    profile = adapter.profile_for_task(
        _research_task_spec(),
        CommandSpec(
            task_id="task_1",
            command=["codex", "exec", "Research OpenClaw."],
            cwd="/workspace/repo",
            target_paths=["deck.pptx"],
            timeout_seconds=3600,
        ),
    )

    assert profile.mode == "custom"
    assert profile.network_allowlist == ["docs.openclaw.ai"]


def test_policy_adapter_can_emit_unrestricted_profile() -> None:
    profile = PolicySandboxAdapter.unrestricted_profile(backend="codex")

    assert profile.mode == "none"
    assert profile.execution_class == "sandbox_local"
