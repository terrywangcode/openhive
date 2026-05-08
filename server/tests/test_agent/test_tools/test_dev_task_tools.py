"""Tests for Keeper dev-task tools and wiring."""

from __future__ import annotations

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hive.agent.config import build_keeper_config
from hive.agent.scope import AgentScope
from hive.agent.tools.keeper_tools import (
    ApplyDevTaskPatchTool,
    GetDevTaskStatusTool,
    StartDevTaskTool,
    _sandbox_base_url,
)
from hive.agent.tools.registry import ToolRegistry
from hive.security.skill_call_validator import SkillCallValidator


def _scope(project_id: str = "proj_dev") -> AgentScope:
    return AgentScope(project_id=project_id, agent_id=f"keeper:{project_id}")


def _mock_response(payload: dict) -> MagicMock:
    response = MagicMock()
    response.json.return_value = payload
    response.raise_for_status.return_value = None
    return response


def _fake_session_factory(mock_session: AsyncMock | None = None):
    if mock_session is None:
        mock_session = AsyncMock()

    @asynccontextmanager
    async def factory():
        yield mock_session

    return factory


def test_sandbox_base_url_defaults_to_local_sandbox_port(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("HIVE_SANDBOX_URL", raising=False)

    assert _sandbox_base_url() == "http://127.0.0.1:8091"


def test_start_dev_task_tool_only_advertises_codex_backend() -> None:
    tool = StartDevTaskTool(scope=_scope())

    backend_schema = tool.parameters_schema()["properties"]["backend"]

    assert backend_schema["enum"] == ["codex"]


@pytest.mark.asyncio
async def test_start_dev_task_posts_to_sandbox():
    tool = StartDevTaskTool(scope=_scope())
    response = _mock_response(
        {
            "id": "task_1",
            "status": "queued",
            "backend": "codex",
            "task_type": "modify_skill",
            "recipe_id": "recipe.tabular_analysis",
            "execution_profile_id": "profile.tabular_transform",
            "latest_event": {"event_type": "created"},
        }
    )
    client = AsyncMock()
    client.post = AsyncMock(return_value=response)
    client.__aenter__.return_value = client
    client.__aexit__.return_value = None

    with patch("hive.agent.tools.keeper_tools.httpx.AsyncClient", return_value=client):
        result = await tool.execute(
            requested_by="pm_user",
            prompt="Update the skill.",
            task_type="analysis",
            recipe_id="recipe.tabular_analysis",
            target_paths=["server/skills/demo"],
        )

    client.post.assert_awaited_once()
    payload = client.post.await_args.kwargs["json"]
    assert payload["recipe_id"] == "recipe.tabular_analysis"
    assert "task_1" in result
    assert "queued" in result
    assert "recipe.tabular_analysis" in result


@pytest.mark.asyncio
async def test_start_dev_task_suggests_waiting_for_presentation_review():
    tool = StartDevTaskTool(scope=_scope())
    response = _mock_response(
        {
            "id": "task_1",
            "status": "running",
            "backend": "codex",
            "task_type": "build_presentation",
            "recipe_id": "recipe.presentation_authoring",
            "execution_profile_id": "profile.presentation_deck_builder",
            "latest_event": {"event_type": "running"},
        }
    )
    client = AsyncMock()
    client.post = AsyncMock(return_value=response)
    client.__aenter__.return_value = client
    client.__aexit__.return_value = None

    with patch("hive.agent.tools.keeper_tools.httpx.AsyncClient", return_value=client):
        result = await tool.execute(
            requested_by="pm_user",
            prompt="Create the deck.",
            task_type="build_presentation",
            recipe_id="recipe.presentation_authoring",
            execution_profile_id="profile.presentation_deck_builder",
            target_paths=["deliverables/launch-review.pptx"],
        )

    assert "wait_for_status=awaiting_approval" in result
    assert "Do not call start_dev_task or discover_capabilities again" in result


@pytest.mark.asyncio
async def test_start_dev_task_infers_presentation_target_paths_from_prompt():
    tool = StartDevTaskTool(scope=_scope())
    response = _mock_response(
        {
            "id": "task_1",
            "status": "queued",
            "backend": "codex",
            "task_type": "build_presentation",
            "recipe_id": "recipe.presentation_authoring",
            "execution_profile_id": "profile.presentation_deck_builder",
            "latest_event": {"event_type": "created"},
        }
    )
    client = AsyncMock()
    client.post = AsyncMock(return_value=response)
    client.__aenter__.return_value = client
    client.__aexit__.return_value = None

    with patch("hive.agent.tools.keeper_tools.httpx.AsyncClient", return_value=client):
        await tool.execute(
            requested_by="pm_user",
            prompt=(
                "Fix scripts/build_launch_deck.py and generate deliverables/launch-review.pptx "
                "from sources/deck-input.json so python3 scripts/validate_launch_deck.py exits successfully."
            ),
            task_type="build_presentation",
            recipe_id="recipe.presentation_authoring",
        )

    payload = client.post.await_args.kwargs["json"]
    assert payload["target_paths"] == [
        "scripts/build_launch_deck.py",
        "deliverables/launch-review.pptx",
    ]
    assert payload["execution_intent"]["requires_artifact_generation"] is True
    assert payload["execution_intent"]["artifact_kind"] == "presentation"
    assert payload["execution_intent"]["runtime_budget_seconds"] == 3600
    assert payload["execution_intent"]["checkpoint_interval_seconds"] == 300
    assert [phase["phase"] for phase in payload["execution_intent"]["phase_plan"]] == [
        "plan",
        "research",
        "author",
        "validate",
        "handoff",
    ]
    assert payload["execution_intent"]["phase_plan"][0]["progress_percent"] == 10


@pytest.mark.asyncio
async def test_start_dev_task_declares_research_intent_for_research_presentation():
    tool = StartDevTaskTool(scope=_scope())
    response = _mock_response(
        {
            "id": "task_1",
            "status": "queued",
            "backend": "codex",
            "task_type": "build_presentation",
            "recipe_id": "recipe.presentation_authoring",
            "latest_event": {"event_type": "created"},
        }
    )
    client = AsyncMock()
    client.post = AsyncMock(return_value=response)
    client.__aenter__.return_value = client
    client.__aexit__.return_value = None

    with patch("hive.agent.tools.keeper_tools.httpx.AsyncClient", return_value=client):
        await tool.execute(
            requested_by="pm_user",
            prompt="Research OpenClaw thoroughly and create a professional PowerPoint.",
            task_type="build_presentation",
            recipe_id="recipe.presentation_authoring",
            target_paths=["presentations/openclaw_research.pptx"],
        )

    payload = client.post.await_args.kwargs["json"]
    assert payload["execution_intent"]["requires_research"] is True
    assert payload["execution_intent"]["requires_fresh_external_data"] is True
    assert payload["execution_intent"]["acceptable_fallbacks"] == [
        "provided_sources",
        "governed_web_research",
        "model_background_only",
    ]
    assert payload["execution_intent"]["research_policy"] == {
        "mode": "auto",
        "allowed_domains": [],
        "citation_required": True,
    }


@pytest.mark.asyncio
async def test_start_dev_task_preserves_custom_phase_plan_for_presentation():
    tool = StartDevTaskTool(scope=_scope())
    response = _mock_response(
        {
            "id": "task_1",
            "status": "queued",
            "backend": "codex",
            "task_type": "build_presentation",
            "recipe_id": "recipe.presentation_authoring",
            "latest_event": {"event_type": "created"},
        }
    )
    client = AsyncMock()
    client.post = AsyncMock(return_value=response)
    client.__aenter__.return_value = client
    client.__aexit__.return_value = None
    custom_phase_plan = [
        {
            "phase": "custom_outline",
            "phase_label": "Custom outline",
            "progress_percent": 20,
            "summary": "Use the PM-provided outline.",
        }
    ]

    with patch("hive.agent.tools.keeper_tools.httpx.AsyncClient", return_value=client):
        await tool.execute(
            requested_by="pm_user",
            prompt="Create a PowerPoint from supplied notes.",
            task_type="build_presentation",
            execution_intent={"phase_plan": custom_phase_plan, "runtime_budget_seconds": 1800},
        )

    payload = client.post.await_args.kwargs["json"]
    assert payload["execution_intent"]["phase_plan"] == custom_phase_plan
    assert payload["execution_intent"]["runtime_budget_seconds"] == 1800
    assert payload["execution_intent"]["requires_artifact_generation"] is True


@pytest.mark.asyncio
async def test_start_dev_task_normalizes_stringified_presentation_lists():
    tool = StartDevTaskTool(scope=_scope())
    response = _mock_response(
        {
            "id": "task_1",
            "status": "queued",
            "backend": "codex",
            "task_type": "build_presentation",
            "recipe_id": "recipe.presentation_authoring",
            "execution_profile_id": "profile.presentation_deck_builder",
            "latest_event": {"event_type": "created"},
        }
    )
    client = AsyncMock()
    client.post = AsyncMock(return_value=response)
    client.__aenter__.return_value = client
    client.__aexit__.return_value = None

    with patch("hive.agent.tools.keeper_tools.httpx.AsyncClient", return_value=client):
        await tool.execute(
            requested_by="pm_user",
            prompt="Create the launch deck.",
            task_type="build_presentation",
            recipe_id="recipe.presentation_authoring",
            target_paths='["scripts/build_launch_deck.py", "deliverables/launch-review.pptx"]',
            acceptance_criteria=(
                '["python3 scripts/validate_launch_deck.py exits 0.", '
                '"deliverables/launch-review.pptx exists and contains the expected slide text."]'
            ),
        )

    payload = client.post.await_args.kwargs["json"]
    assert payload["target_paths"] == [
        "scripts/build_launch_deck.py",
        "deliverables/launch-review.pptx",
    ]
    assert payload["acceptance_criteria"] == [
        "python3 scripts/validate_launch_deck.py exits 0.",
        "deliverables/launch-review.pptx exists and contains the expected slide text.",
    ]


@pytest.mark.asyncio
async def test_get_dev_task_status_fetches_from_sandbox():
    tool = GetDevTaskStatusTool(scope=_scope())
    response = _mock_response(
        {
            "id": "task_1",
            "status": "running",
            "backend": "codex",
            "task_type": "modify_skill",
            "latest_event": {"event_type": "started"},
        }
    )
    client = AsyncMock()
    client.get = AsyncMock(return_value=response)
    client.__aenter__.return_value = client
    client.__aexit__.return_value = None

    with patch("hive.agent.tools.keeper_tools.httpx.AsyncClient", return_value=client):
        result = await tool.execute(task_id="task_1")

    assert client.get.await_count >= 1
    assert "task_1" in result
    assert "running" in result


@pytest.mark.asyncio
async def test_get_dev_task_status_waits_until_requested_status():
    tool = GetDevTaskStatusTool(scope=_scope())
    running_response = _mock_response(
        {
            "id": "task_1",
            "status": "running",
            "backend": "codex",
            "task_type": "build_presentation",
            "latest_event": {"event_type": "running"},
        }
    )
    review_response = _mock_response(
        {
            "id": "task_1",
            "status": "awaiting_approval",
            "backend": "codex",
            "task_type": "build_presentation",
            "latest_event": {"event_type": "awaiting_approval"},
            "patch_manifest": {
                "patch_path": "/sandbox/tasks/task_1/artifacts/changes.patch",
                "changed_files": ["deliverables/launch-review.pptx"],
            },
        }
    )
    client = AsyncMock()
    client.get = AsyncMock(side_effect=[running_response] * 6 + [review_response])
    client.__aenter__.return_value = client
    client.__aexit__.return_value = None

    with (
        patch("hive.agent.tools.keeper_tools.httpx.AsyncClient", return_value=client),
        patch("hive.agent.tools.keeper_tools.asyncio.sleep", new=AsyncMock()),
    ):
        result = await tool.execute(
            task_id="task_1",
            wait_for_status="awaiting_approval",
            max_wait_seconds=5,
        )

    assert client.get.await_count == 7
    assert "awaiting_approval" in result
    assert "ready for PM review" in result


@pytest.mark.asyncio
async def test_get_dev_task_status_accepts_string_wait_seconds():
    tool = GetDevTaskStatusTool(scope=_scope())
    review_response = _mock_response(
        {
            "id": "task_1",
            "status": "awaiting_approval",
            "backend": "codex",
            "task_type": "build_presentation",
            "latest_event": {"event_type": "awaiting_approval"},
        }
    )
    client = AsyncMock()
    client.get = AsyncMock(return_value=review_response)
    client.__aenter__.return_value = client
    client.__aexit__.return_value = None

    with patch("hive.agent.tools.keeper_tools.httpx.AsyncClient", return_value=client):
        result = await tool.execute(
            task_id="task_1",
            wait_for_status="awaiting_approval",
            max_wait_seconds="300",
        )

    assert "awaiting_approval" in result


@pytest.mark.asyncio
async def test_get_dev_task_status_includes_review_summary():
    tool = GetDevTaskStatusTool(scope=_scope())
    response = _mock_response(
        {
            "id": "task_1",
            "status": "awaiting_approval",
            "backend": "codex",
            "task_type": "modify_skill",
            "latest_event": {"event_type": "awaiting_approval"},
            "patch_manifest": {
                "patch_path": "/sandbox/tasks/task_1/artifacts/changes.patch",
                "changed_files": ["server/skills/demo/file.py"],
            },
            "test_summary": {"summary": "pytest -q passed"},
        }
    )
    client = AsyncMock()
    client.get = AsyncMock(return_value=response)
    client.__aenter__.return_value = client
    client.__aexit__.return_value = None

    with patch("hive.agent.tools.keeper_tools.httpx.AsyncClient", return_value=client):
        result = await tool.execute(task_id="task_1")

    assert "awaiting_approval" in result
    assert "server/skills/demo/file.py" in result
    assert "pytest -q passed" in result
    assert "ready for PM review" in result


@pytest.mark.asyncio
async def test_get_dev_task_status_includes_runtime_mapping():
    tool = GetDevTaskStatusTool(scope=_scope())
    response = _mock_response(
        {
            "id": "task_1",
            "status": "running",
            "backend": "codex",
            "task_type": "modify_skill",
            "latest_event": {"event_type": "started"},
            "runtime": {
                "backend_run_id": "run_123",
                "status": "running",
                "execution_class": "sandbox_networked",
            },
        }
    )
    client = AsyncMock()
    client.get = AsyncMock(return_value=response)
    client.__aenter__.return_value = client
    client.__aexit__.return_value = None

    with patch("hive.agent.tools.keeper_tools.httpx.AsyncClient", return_value=client):
        result = await tool.execute(task_id="task_1")

    assert "run_123" in result
    assert "sandbox_networked" in result


@pytest.mark.asyncio
async def test_apply_dev_task_patch_posts_approval_decision():
    tool = ApplyDevTaskPatchTool(scope=_scope())
    response = _mock_response(
        {
            "id": "task_1",
            "status": "applied",
            "backend": "codex",
            "task_type": "modify_skill",
            "latest_event": {"event_type": "applied"},
            "patch_manifest": {
                "patch_path": "/sandbox/tasks/task_1/artifacts/changes.patch",
                "changed_files": ["server/skills/demo/file.py"],
            },
        }
    )
    client = AsyncMock()
    client.post = AsyncMock(return_value=response)
    client.__aenter__.return_value = client
    client.__aexit__.return_value = None

    with patch("hive.agent.tools.keeper_tools.httpx.AsyncClient", return_value=client):
        result = await tool.execute(task_id="task_1", approved=True, comment="PM approved")

    client.post.assert_awaited_once()
    assert "applied" in result
    assert "server/skills/demo/file.py" in result


def test_build_keeper_config_includes_dev_task_tools():
    cfg = build_keeper_config("proj_dev", {"project": {"name": "Proj Dev"}})

    assert "start_dev_task" in cfg.tools
    assert "get_dev_task_status" in cfg.tools
    assert "apply_dev_task_patch" in cfg.tools


def test_skill_call_validator_blocks_scout_dev_task_tools():
    validator = SkillCallValidator()
    scout_scope = AgentScope(project_id="proj_dev", group_id="grp_1", agent_id="scout:proj_dev:grp_1")

    for tool_name in ("start_dev_task", "get_dev_task_status", "apply_dev_task_patch"):
        allowed, reason = validator.validate(scout_scope, tool_name, {})
        assert not allowed
        assert "not permitted" in reason.lower() or "whitelist" in reason.lower() or "role" in reason.lower()


@pytest.mark.asyncio
async def test_tool_registry_audits_start_dev_task():
    scope = _scope()
    registry = ToolRegistry(tool_names=[], scope=scope, session_factory=_fake_session_factory())
    call = MagicMock()
    call.name = "start_dev_task"
    call.id = "tc_start_dev_task"
    call.arguments = {"prompt": "Update the skill.", "requested_by": "pm_user"}
    result = {"role": "tool", "tool_use_id": call.id, "content": "Dev task task_1 is queued."}

    with patch("hive.agent.tools.registry.ScopedDB") as mock_scoped_db_cls:
        mock_db = AsyncMock()
        mock_scoped_db_cls.return_value = mock_db

        await registry._after_tool_call(call, result)

    tables_written = [c.args[0] for c in mock_db.insert.call_args_list]
    assert "agent_changes" in tables_written
