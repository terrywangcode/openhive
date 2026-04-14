"""Tests for the shared runtime policy model."""

from __future__ import annotations

from hive.agent.config import MemoryConfig
from hive.agent.runtime_policy import build_runtime_policy


def test_build_runtime_policy_reflects_memory_config():
    policy = build_runtime_policy(
        role="keeper",
        memory_config=MemoryConfig(
            path="projects/demo/MEMORY.md",
            compact_enabled=True,
            compact_threshold=0.8,
            session_scratch_max_tokens=222,
            session_scratch_min_messages=9,
            session_scratch_message_delta=5,
        ),
    )

    assert policy.role == "keeper"
    assert policy.profile_name == "keeper_default"
    assert policy.context.compaction_threshold == 0.8
    assert policy.memory.compact_enabled is True
    assert policy.memory.compact_threshold == 0.8
    assert policy.memory.session_scratch_max_tokens == 222
    assert policy.memory.session_scratch_min_messages == 9
    assert policy.memory.session_scratch_message_delta == 5
    assert policy.delegation.allow_child_agents is False


def test_build_runtime_policy_exposes_loader_order_and_tool_policy():
    policy = build_runtime_policy(role="scout")

    assert policy.memory.loader_order[:3] == (
        "identity",
        "project_memory",
        "persisted_session_summary",
    )
    assert "start_dev_task" in policy.tools.notify_pm_tools
    assert policy.tools.microcompact_max_chars == 1200
    assert policy.memory.auto_recall_enabled is True
    assert policy.memory.auto_recall_top_k == 3
    assert policy.memory.auto_recall_max_tokens == 220
