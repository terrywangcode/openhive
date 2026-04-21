"""Tests for built-in worker profiles over HiveAgent configuration."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hive.agent.config import AgentConfig, DelegationConfig, LLMConfig, MemoryConfig
from hive.agent.profiles import build_worker_config, get_worker_profile, list_worker_profiles
from hive.agent.providers.base import LLMResponse, TokenUsage, ToolCall
from hive.agent.runtime import HiveAgent
from hive.agent.runtime_policy import build_runtime_policy
from hive.agent.scope import AgentScope
from hive.errors import HiveError, NotFoundError


def _llm_response(text: str, tool_calls=None) -> LLMResponse:
    return LLMResponse(
        text=text,
        tool_calls=tool_calls,
        usage=TokenUsage(input_tokens=10, output_tokens=5),
        stop_reason="stop" if not tool_calls else "tool_use",
    )


def test_list_worker_profiles_exposes_builtin_profiles():
    assert list_worker_profiles() == ["explorer", "general_worker", "verifier"]


def test_get_worker_profile_raises_for_unknown_name():
    with pytest.raises(NotFoundError):
        get_worker_profile("unknown_worker")


def test_build_worker_config_uses_profile_defaults():
    config = build_worker_config(
        "explorer",
        parent_scope=AgentScope(project_id="proj_a", group_id="grp_a", agent_id="keeper:proj_a"),
        worker_id="worker:proj_a:explorer:1",
    )

    assert config.role == "worker"
    assert config.profile_name == "explorer"
    assert config.scope.project_id == "proj_a"
    assert config.scope.group_id == "grp_a"
    assert config.scope.agent_id == "worker:proj_a:explorer:1"
    assert config.memory_config.path.endswith(
        "projects/proj_a/groups/grp_a/workers/worker_proj_a_explorer_1/MEMORY.md"
    )
    assert config.max_turns == 10
    assert config.llm.temperature == 0.1
    assert config.tools == ["query_data", "get_dev_task_status", "get_pipeline_status", "recall_memory"]


def test_build_worker_config_allows_overrides():
    config = build_worker_config(
        "general_worker",
        parent_scope=AgentScope(project_id="proj_b", agent_id="keeper:proj_b"),
        worker_id="worker:proj_b:general:1",
        system_prompt_suffix="Focus only on deployment validation.",
        tools=["query_data"],
        llm=LLMConfig(model="claude-haiku-4-5-20251001", temperature=0.2),
    )

    assert config.tools == ["query_data"]
    assert config.llm.model == "claude-haiku-4-5-20251001"
    assert config.llm.temperature == 0.2
    assert "deployment validation" in config.system_prompt


def test_build_runtime_policy_uses_profile_name_and_delegation_config():
    policy = build_runtime_policy(
        role="worker",
        profile_name="verifier",
        memory_config=MemoryConfig(path="projects/demo/workers/verifier/MEMORY.md"),
        delegation_config=DelegationConfig(
            allow_child_agents=True,
            max_child_depth=1,
            scheduling_mode="serial",
        ),
    )

    assert policy.role == "worker"
    assert policy.profile_name == "verifier"
    assert policy.delegation.allow_child_agents is True
    assert policy.delegation.max_child_depth == 1
    assert policy.delegation.scheduling_mode == "serial"


@pytest.mark.asyncio
async def test_hive_agent_uses_configured_max_turns(tmp_path: Path):
    (tmp_path / "MEMORY.md").write_text("", encoding="utf-8")
    config = AgentConfig(
        agent_id="worker:test",
        role="worker",
        profile_name="general_worker",
        system_prompt="You are a worker.",
        scope=AgentScope(project_id="test", agent_id="worker:test"),
        memory_config=MemoryConfig(path=str(tmp_path / "MEMORY.md")),
        llm=LLMConfig(model="claude-sonnet-4-6"),
        tools=[],
        max_turns=3,
    )
    agent = HiveAgent(config)

    registry_mock = MagicMock()
    registry_mock.schemas.return_value = []
    registry_mock.execute_envelopes = AsyncMock(return_value=[])
    agent.tools = registry_mock

    call_count = 0

    async def _mock_chat(messages, tools=None):
        nonlocal call_count
        call_count += 1
        return _llm_response(
            "",
            tool_calls=[ToolCall(id=f"id_{call_count}", name="noop", arguments={})],
        )

    with patch.object(agent.llm, "chat", new=_mock_chat):
        with pytest.raises(HiveError, match="after 3 turns"):
            await agent.run("loop forever")
