"""Tests for AgentScope — immutability and path derivation."""

import pytest

from hive.agent.scope import AgentScope


def test_scope_is_frozen():
    scope = AgentScope(project_id="proj_a", agent_id="keeper:proj_a")
    with pytest.raises((AttributeError, TypeError)):
        scope.project_id = "proj_b"  # type: ignore[misc]


def test_keeper_memory_path():
    scope = AgentScope(project_id="project_alpha", agent_id="keeper:project_alpha")
    assert scope.memory_path.as_posix() == "projects/project_alpha/MEMORY.md"
    assert scope.group_id is None


def test_scout_memory_path():
    scope = AgentScope(
        project_id="project_alpha",
        group_id="oc_feishu_001",
        agent_id="scout:project_alpha:oc_feishu_001",
    )
    assert scope.memory_path.as_posix() == "projects/project_alpha/groups/oc_feishu_001/MEMORY.md"


def test_platform_scope():
    scope = AgentScope(project_id="__platform__", agent_id="queen")
    assert scope.is_platform_level is True


def test_regular_scope_not_platform():
    scope = AgentScope(project_id="some_project", agent_id="keeper:some_project")
    assert scope.is_platform_level is False


def test_scope_equality():
    s1 = AgentScope(project_id="proj", group_id="g1", agent_id="scout:proj:g1")
    s2 = AgentScope(project_id="proj", group_id="g1", agent_id="scout:proj:g1")
    assert s1 == s2


def test_scope_inequality():
    s1 = AgentScope(project_id="proj_a")
    s2 = AgentScope(project_id="proj_b")
    assert s1 != s2
