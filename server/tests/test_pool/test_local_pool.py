"""Tests for LocalAgentPool — create/release lifecycle and idle cleanup."""

import asyncio
import time
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hive.agent.config import AgentConfig, LLMConfig, MemoryConfig
from hive.agent.run_state import RunResumeRequest, RunResumeStatus
from hive.agent.scope import AgentScope
from hive.errors import PoolError
from hive.governance.approval_results import ToolApprovalResult, ToolApprovalStatus
from hive.pool.base import AgentResumeRunResult, DelegationContext
from hive.pool.local import LocalAgentPool
from hive.skills.assignments import SkillAssignment


def _config(agent_id: str = "keeper:test", role: str = "keeper") -> AgentConfig:
    return AgentConfig(
        agent_id=agent_id,
        role=role,
        system_prompt="test",
        scope=AgentScope(project_id="test", agent_id=agent_id),
        memory_config=MemoryConfig(path="/tmp/test_MEMORY.md"),
        llm=LLMConfig(model="claude-sonnet-4-6"),
        tools=[],
    )


def _write_skill(
    skills_root: Path,
    skill_name: str,
    *,
    required_credentials: list[str],
) -> None:
    skill_root = skills_root / skill_name
    scripts_dir = skill_root / "scripts"
    scripts_dir.mkdir(parents=True, exist_ok=True)
    (skill_root / "SKILL.md").write_text(
        (
            "---\n"
            f"name: {skill_name}\n"
            "version: '1.0.0'\n"
            f"required_credentials: {required_credentials!r}\n"
            "---\n"
        ),
        encoding="utf-8",
    )
    (scripts_dir / "run.py").write_text('print("ok")\n', encoding="utf-8")


def _scout_config(*, skills: list[SkillAssignment]) -> AgentConfig:
    return AgentConfig(
        agent_id="scout:test:group-1",
        role="scout",
        system_prompt="test",
        scope=AgentScope(project_id="test", group_id="group-1", agent_id="scout:test:group-1"),
        memory_config=MemoryConfig(path="/tmp/test_MEMORY.md"),
        llm=LLMConfig(model="claude-sonnet-4-6"),
        tools=[],
        skills=skills,
    )


def _keeper_config(*, skills: list[SkillAssignment]) -> AgentConfig:
    return AgentConfig(
        agent_id="keeper:test",
        role="keeper",
        system_prompt="test",
        scope=AgentScope(project_id="test", agent_id="keeper:test"),
        memory_config=MemoryConfig(path="/tmp/test_MEMORY.md"),
        llm=LLMConfig(model="claude-sonnet-4-6"),
        tools=[],
        skills=skills,
    )


@pytest.mark.asyncio
async def test_get_or_create_returns_agent():
    pool = LocalAgentPool()
    with (
        patch("hive.pool.local.HiveAgent") as mock_agent,
        patch("hive.pool.local.resolve_project_evolution_plugin", return_value="plugin") as resolve_plugin,
    ):
        instance = MagicMock()
        instance.memory = MagicMock()
        instance.memory.save_on_release = AsyncMock()
        instance._last_active = time.time()
        mock_agent.return_value = instance

        agent = await pool.get_or_create(_config())
        assert agent is instance
        assert "keeper:test" in pool.active
        assert mock_agent.call_args.kwargs["evolution_plugin"] == "plugin"
        resolve_plugin.assert_called_once()


@pytest.mark.asyncio
async def test_get_or_create_returns_existing():
    pool = LocalAgentPool()
    existing = MagicMock()
    existing.touch = MagicMock()
    pool.active["keeper:test"] = existing

    agent = await pool.get_or_create(_config())
    assert agent is existing
    existing.touch.assert_called_once()


@pytest.mark.asyncio
async def test_resume_run_routes_through_managed_agent():
    pool = LocalAgentPool()
    existing = MagicMock()
    existing.touch = MagicMock()
    resume_result = AgentResumeRunResult(status=RunResumeStatus.RESUMED, reply="resumed")
    existing.resume_from_run_state = AsyncMock(return_value=resume_result)
    pool.active["keeper:test"] = existing
    request = RunResumeRequest(
        run_id="run_approval",
        approval_request_id="approval_1",
        tool_use_id="tool_1",
        approval_result=ToolApprovalResult(
            tool_use_id="tool_1",
            approval_request_id="approval_1",
            status=ToolApprovalStatus.REJECTED,
            model_visible_message="Rejected.",
        ),
    )

    result = await pool.resume_run(config=_config(), request=request, session_id="session_1")

    assert result == resume_result
    existing.touch.assert_called_once()
    existing.resume_from_run_state.assert_awaited_once_with(
        request,
        session_id="session_1",
        delegation=None,
    )


@pytest.mark.asyncio
async def test_release_removes_agent_and_saves_memory():
    pool = LocalAgentPool()
    agent_mock = MagicMock()
    agent_mock.memory = MagicMock()
    agent_mock.memory.save_on_release = AsyncMock()
    pool.active["keeper:test"] = agent_mock

    await pool.release("keeper:test")

    agent_mock.memory.save_on_release.assert_called_once()
    assert "keeper:test" not in pool.active


@pytest.mark.asyncio
async def test_release_noop_for_unknown_agent():
    pool = LocalAgentPool()
    await pool.release("nonexistent")  # should not raise


@pytest.mark.asyncio
async def test_list_agents_returns_status():
    pool = LocalAgentPool()
    agent_mock = MagicMock()
    agent_mock.config = MagicMock()
    agent_mock.config.role = "keeper"
    agent_mock._last_active = time.time()
    agent_mock.is_idle = False
    pool.active["keeper:test"] = agent_mock

    result = await pool.list_agents()
    assert len(result) == 1
    assert result[0]["agent_id"] == "keeper:test"
    assert result[0]["role"] == "keeper"


@pytest.mark.asyncio
async def test_capacity_limit_raises_after_timeout():
    pool = LocalAgentPool()
    pool.MAX_ACTIVE = 1

    # Fill the pool
    agent_mock = MagicMock()
    agent_mock.touch = MagicMock()
    pool.active["keeper:existing"] = agent_mock

    # Monkey-patch _wait_for_slot to expire immediately
    async def _instant_fail():
        from hive.errors import PoolError
        raise PoolError("Agent pool at capacity (1 active agents). Try again later.")

    pool._wait_for_slot = _instant_fail

    with patch("hive.pool.local.HiveAgent"):
        with pytest.raises(PoolError, match="capacity"):
            await pool.get_or_create(_config("keeper:new"))


@pytest.mark.asyncio
async def test_get_or_create_waits_without_holding_lock() -> None:
    pool = LocalAgentPool(max_active=1)

    existing = MagicMock()
    existing.touch = MagicMock()
    existing.memory = MagicMock()
    existing.memory.save_on_release = AsyncMock()
    pool.active["keeper:existing"] = existing

    async def _short_wait() -> None:
        deadline = time.time() + 0.2
        while len(pool.active) >= pool.MAX_ACTIVE:
            if time.time() > deadline:
                raise PoolError("Agent pool at capacity (1 active agents). Try again later.")
            await asyncio.sleep(0.01)

    pool._wait_for_slot = _short_wait

    async def _release_existing() -> None:
        await asyncio.sleep(0.05)
        await pool.release("keeper:existing")

    release_task = asyncio.create_task(_release_existing())

    with (
        patch("hive.pool.local.HiveAgent") as mock_agent,
        patch("hive.pool.local.resolve_project_evolution_plugin", return_value="plugin"),
    ):
        instance = MagicMock()
        instance.memory = MagicMock()
        instance.memory.save_on_release = AsyncMock()
        instance._last_active = time.time()
        mock_agent.return_value = instance

        agent = await pool.get_or_create(_config("keeper:new"))

    await release_task

    assert agent is instance
    assert "keeper:new" in pool.active


@pytest.mark.asyncio
async def test_get_or_create_threads_rate_limit_backend():
    backend = MagicMock()
    pool = LocalAgentPool(rate_limit_backend=backend)
    with patch("hive.pool.local.HiveAgent") as mock_agent:
        instance = MagicMock()
        instance.memory = MagicMock()
        instance.memory.save_on_release = AsyncMock()
        instance._last_active = time.time()
        mock_agent.return_value = instance

        await pool.get_or_create(_config())

    assert mock_agent.call_args.kwargs["rate_limit_backend"] is backend


@pytest.mark.asyncio
async def test_get_or_create_uses_relay_without_passing_api_key():
    proxy = MagicMock()
    proxy.resolve_sync.return_value = "llm-key"
    pool = LocalAgentPool(credential_proxy=proxy)

    with patch("hive.pool.local.HiveAgent") as mock_agent:
        instance = MagicMock()
        instance.memory = MagicMock()
        instance.memory.save_on_release = AsyncMock()
        instance._last_active = time.time()
        mock_agent.return_value = instance

        await pool.get_or_create(_config())

    assert mock_agent.call_args.kwargs["api_key"] is None
    assert mock_agent.call_args.kwargs["llm_relay"] is not None


@pytest.mark.asyncio
async def test_get_or_create_registers_builtin_skill_credentials(tmp_path):
    workspace = tmp_path / "projects"
    workspace.mkdir()
    _write_skill(tmp_path / "skills", "builtin-skill", required_credentials=["SLACK_BOT_TOKEN", "NOTION_API_KEY"])
    proxy = MagicMock()
    pool = LocalAgentPool(credential_proxy=proxy, workspace=workspace)
    config = _scout_config(
        skills=[SkillAssignment(name="builtin-skill", version="1.0.0", source="builtin")]
    )

    with patch("hive.pool.local.HiveAgent") as mock_agent:
        instance = MagicMock()
        instance.memory = MagicMock()
        instance.memory.save_on_release = AsyncMock()
        instance._last_active = time.time()
        mock_agent.return_value = instance
        proxy.resolve_sync.return_value = "llm-key"

        await pool.get_or_create(config)

    proxy.register_agent.assert_called_once_with(
        config.agent_id,
        {"SLACK_BOT_TOKEN", "NOTION_API_KEY"},
    )


@pytest.mark.asyncio
async def test_get_or_create_registers_project_local_skill_credentials(tmp_path):
    workspace = tmp_path / "projects"
    workspace.mkdir()
    _write_skill(
        workspace / "test" / "skills" / "promoted",
        "project-skill",
        required_credentials=["DINGTALK_ACCESS_TOKEN"],
    )
    proxy = MagicMock()
    pool = LocalAgentPool(credential_proxy=proxy, workspace=workspace)
    config = _scout_config(
        skills=[SkillAssignment(name="project-skill", version="1.0.0", source="project-local")]
    )

    with patch("hive.pool.local.HiveAgent") as mock_agent:
        instance = MagicMock()
        instance.memory = MagicMock()
        instance.memory.save_on_release = AsyncMock()
        instance._last_active = time.time()
        mock_agent.return_value = instance
        proxy.resolve_sync.return_value = "llm-key"

        await pool.get_or_create(config)

    proxy.register_agent.assert_called_once_with(
        config.agent_id,
        {"DINGTALK_ACCESS_TOKEN"},
    )


@pytest.mark.asyncio
async def test_get_or_create_registers_union_of_mixed_skill_credentials(tmp_path):
    workspace = tmp_path / "projects"
    workspace.mkdir()
    _write_skill(tmp_path / "skills", "builtin-skill", required_credentials=["GITHUB_TOKEN"])
    _write_skill(
        workspace / "test" / "skills" / "promoted",
        "project-skill",
        required_credentials=["DINGTALK_APP_SECRET", "NOTION_API_KEY"],
    )
    proxy = MagicMock()
    pool = LocalAgentPool(credential_proxy=proxy, workspace=workspace)
    config = _scout_config(
        skills=[
            SkillAssignment(name="builtin-skill", version="1.0.0", source="builtin"),
            SkillAssignment(name="project-skill", version="1.0.0", source="project-local"),
        ]
    )

    with patch("hive.pool.local.HiveAgent") as mock_agent:
        instance = MagicMock()
        instance.memory = MagicMock()
        instance.memory.save_on_release = AsyncMock()
        instance._last_active = time.time()
        mock_agent.return_value = instance
        proxy.resolve_sync.return_value = "llm-key"

        await pool.get_or_create(config)

    proxy.register_agent.assert_called_once_with(
        config.agent_id,
        {"GITHUB_TOKEN", "DINGTALK_APP_SECRET", "NOTION_API_KEY"},
    )


@pytest.mark.asyncio
async def test_get_or_create_registers_keeper_skill_credentials_from_assignments(tmp_path):
    workspace = tmp_path / "projects"
    workspace.mkdir()
    _write_skill(
        workspace / "test" / "skills" / "promoted",
        "keeper-skill",
        required_credentials=["LINEAR_API_KEY", "NOTION_API_KEY"],
    )
    proxy = MagicMock()
    pool = LocalAgentPool(credential_proxy=proxy, workspace=workspace)
    config = _keeper_config(
        skills=[SkillAssignment(name="keeper-skill", version="1.0.0", source="project-local")]
    )

    with patch("hive.pool.local.HiveAgent") as mock_agent:
        instance = MagicMock()
        instance.memory = MagicMock()
        instance.memory.save_on_release = AsyncMock()
        instance._last_active = time.time()
        mock_agent.return_value = instance
        proxy.resolve_sync.return_value = "llm-key"

        await pool.get_or_create(config)

    proxy.register_agent.assert_called_once_with(
        config.agent_id,
        {"LINEAR_API_KEY", "NOTION_API_KEY"},
    )


@pytest.mark.asyncio
async def test_get_or_create_registers_empty_keeper_credentials_when_no_skills(tmp_path):
    workspace = tmp_path / "projects"
    workspace.mkdir()
    proxy = MagicMock()
    pool = LocalAgentPool(credential_proxy=proxy, workspace=workspace)
    config = _keeper_config(skills=[])

    with patch("hive.pool.local.HiveAgent") as mock_agent:
        instance = MagicMock()
        instance.memory = MagicMock()
        instance.memory.save_on_release = AsyncMock()
        instance._last_active = time.time()
        mock_agent.return_value = instance
        proxy.resolve_sync.return_value = "llm-key"

        await pool.get_or_create(config)

    proxy.register_agent.assert_called_once_with(config.agent_id, set())


@pytest.mark.asyncio
async def test_child_agent_lifecycle_runs_inputs_and_closes():
    pool = LocalAgentPool()
    parent = MagicMock()
    parent.config = _config("keeper:parent")
    pool.active["keeper:parent"] = parent

    with patch("hive.pool.local.HiveAgent") as mock_agent:
        child = MagicMock()
        child.run = AsyncMock(side_effect=["first result", "second result"])
        child.memory = MagicMock()
        child.memory.save_on_release = AsyncMock()
        child._last_active = time.time()
        child.touch = MagicMock()
        child.is_idle = False
        mock_agent.return_value = child

        child_status = await pool.spawn_child(
            parent_agent_id="keeper:parent",
            config=_config("worker:child", role="worker"),
            initial_input="first",
            delegation=DelegationContext(
                parent_agent_id="keeper:parent",
                parent_run_id="run_parent",
                child_task_id="",
                target_kind="worker_profile",
                target_ref="explorer",
                profile_name="explorer",
            ),
        )

        first = await pool.wait_for_result(child_status.task_id, timeout_seconds=1)
        assert first.status == "completed"
        assert first.last_output == "first result"

        queued = await pool.send_input(child_status.task_id, "second")
        assert queued.status == "queued"

        second = await pool.wait_for_result(child_status.task_id, timeout_seconds=1)
        assert second.last_output == "second result"

        rows = await pool.list_child_tasks(parent_agent_id="keeper:parent")
        assert len(rows) == 1
        assert rows[0].child_agent_id == "worker:child"

        await pool.close_child(child_status.task_id)

    first_call = child.run.await_args_list[0]
    assert first_call.kwargs["delegation"] is not None
    assert first_call.kwargs["delegation"].child_task_id == child_status.task_id
    child.memory.save_on_release.assert_awaited_once()
    assert "worker:child" not in pool.active


@pytest.mark.asyncio
async def test_spawn_child_enforces_parent_scope():
    pool = LocalAgentPool()
    parent = MagicMock()
    parent.config = AgentConfig(
        agent_id="scout:test:grp_1",
        role="scout",
        system_prompt="test",
        scope=AgentScope(project_id="test", group_id="grp_1", agent_id="scout:test:grp_1"),
        memory_config=MemoryConfig(path="/tmp/test_MEMORY.md"),
        llm=LLMConfig(model="claude-sonnet-4-6"),
        tools=[],
    )
    pool.active[parent.config.agent_id] = parent

    with pytest.raises(PoolError, match="group scope"):
        await pool.spawn_child(
            parent_agent_id=parent.config.agent_id,
            config=AgentConfig(
                agent_id="worker:test",
                role="worker",
                system_prompt="test",
                scope=AgentScope(project_id="test", group_id="grp_2", agent_id="worker:test"),
                memory_config=MemoryConfig(path="/tmp/worker_MEMORY.md"),
                llm=LLMConfig(model="claude-sonnet-4-6"),
                tools=[],
            ),
        )
