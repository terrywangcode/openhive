"""Scenario 4 — Keeper creates a Dev Task, reviews, and applies the patch.

Layer 1: Direct tool.execute() tests with mocked httpx for sandbox API.
Layer 2: Keeper tools against a real sandbox app with deterministic temp-repo execution.
Layer 3: agent.run() against a real sandbox-backed dev-task lifecycle.
"""

from __future__ import annotations

import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from hive.agent.scope import AgentScope
from hive.agent.tools.keeper_tools import (
    ApplyDevTaskPatchTool,
    GetDevTaskStatusTool,
    StartDevTaskTool,
)
from tests.sandbox_harness import real_sandbox_harness

from .conftest import disable_runtime_tool_approvals, text_response, tool_response


def _scope(project_id: str = "test_proj") -> AgentScope:
    return AgentScope(project_id=project_id, agent_id=f"keeper:{project_id}")


def _mock_httpx_response(
    *,
    status_code: int = 200,
    json_data: dict | None = None,
    text: str = "",
):
    """Return a mock httpx.Response with required methods."""
    response = MagicMock()
    response.status_code = status_code
    response.text = text
    response.json = MagicMock(return_value=json_data or {})
    if status_code >= 400:
        response.raise_for_status = MagicMock(
            side_effect=httpx.HTTPStatusError(
                "error",
                request=MagicMock(),
                response=response,
            )
        )
    else:
        response.raise_for_status = MagicMock(return_value=None)
    return response


def _mock_httpx_client(response):
    """Return a context manager that yields a mock AsyncClient."""
    client = MagicMock()
    client.post = AsyncMock(return_value=response)
    client.get = AsyncMock(return_value=response)
    ctx = MagicMock()
    ctx.__aenter__ = AsyncMock(return_value=client)
    ctx.__aexit__ = AsyncMock(return_value=None)
    return ctx, client


# ---------------------------------------------------------------------------
# Layer 1 — StartDevTaskTool
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
class TestStartDevTaskTool:
    """Direct tool.execute() tests for StartDevTaskTool with mocked httpx."""

    async def test_start_dev_task_posts_to_sandbox(self):
        scope = _scope()
        tool = StartDevTaskTool(scope=scope)

        task_response = _mock_httpx_response(
            status_code=200,
            json_data={
                "id": "dt-001",
                "status": "pending",
                "backend": "codex",
                "task_type": "modify_project_asset",
            },
        )
        ctx, client = _mock_httpx_client(task_response)

        with patch("hive.agent.tools.keeper_tools.httpx.AsyncClient", return_value=ctx):
            result = await tool.execute(
                requested_by="auto-keeper",
                prompt="Fix the bug in router.py",
                target_paths=["server/hive/gateway/router.py"],
                acceptance_criteria=["tests pass"],
                backend="codex",
                network_mode="disabled",
            )

        client.post.assert_awaited_once()
        call_args = client.post.call_args
        assert "/dev-tasks" in call_args[0][0]
        payload = call_args[1]["json"]
        assert payload["requested_by"] == "auto-keeper"
        assert payload["prompt"] == "Fix the bug in router.py"
        assert payload["network_mode"] == "disabled"
        assert "dt-001" in result

    async def test_start_dev_task_sandbox_unavailable(self):
        """ConnectionError from httpx should return graceful message."""
        scope = _scope()
        tool = StartDevTaskTool(scope=scope)

        client = MagicMock()
        client.post = AsyncMock(side_effect=httpx.ConnectError("connection refused"))
        ctx = MagicMock()
        ctx.__aenter__ = AsyncMock(return_value=client)
        ctx.__aexit__ = AsyncMock(return_value=None)

        with patch("hive.agent.tools.keeper_tools.httpx.AsyncClient", return_value=ctx):
            result = await tool.execute(
                requested_by="auto-keeper",
                prompt="Fix bug",
            )

        assert "sandbox unavailable" in result.lower() or "failed" in result.lower()

    async def test_start_dev_task_sandbox_error_status(self):
        """500 response should return error message."""
        scope = _scope()
        tool = StartDevTaskTool(scope=scope)

        error_response = _mock_httpx_response(
            status_code=500,
            text="Internal Server Error",
        )
        ctx, _ = _mock_httpx_client(error_response)

        with patch("hive.agent.tools.keeper_tools.httpx.AsyncClient", return_value=ctx):
            result = await tool.execute(
                requested_by="auto-keeper",
                prompt="Fix bug",
            )

        assert "500" in result or "failed" in result.lower()


# ---------------------------------------------------------------------------
# Layer 1 — GetDevTaskStatusTool
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
class TestGetDevTaskStatusTool:
    """Direct tool.execute() tests for GetDevTaskStatusTool."""

    async def test_get_dev_task_status_returns_summary(self):
        scope = _scope()
        tool = GetDevTaskStatusTool(scope=scope)

        status_response = _mock_httpx_response(
            status_code=200,
            json_data={
                "id": "dt-001",
                "status": "running",
                "backend": "codex",
                "task_type": "modify_project_asset",
            },
        )
        ctx, _ = _mock_httpx_client(status_response)

        with patch("hive.agent.tools.keeper_tools.httpx.AsyncClient", return_value=ctx):
            result = await tool.execute(task_id="dt-001")

        assert "dt-001" in result
        assert "running" in result.lower()

    async def test_get_dev_task_status_awaiting_approval_includes_diff(self):
        """Status awaiting_approval should include diff review details."""
        scope = _scope()
        tool = GetDevTaskStatusTool(scope=scope)

        status_response = _mock_httpx_response(
            status_code=200,
            json_data={
                "id": "dt-001",
                "status": "awaiting_approval",
                "backend": "codex",
                "task_type": "modify_project_asset",
                "patch_manifest": {"changed_files": ["router.py", "test_router.py"]},
                "test_summary": {"summary": "2 passed, 0 failed"},
            },
        )
        ctx, _ = _mock_httpx_client(status_response)

        with patch("hive.agent.tools.keeper_tools.httpx.AsyncClient", return_value=ctx):
            result = await tool.execute(task_id="dt-001")

        assert "router.py" in result
        assert "2 passed" in result or "test" in result.lower()

    async def test_get_dev_task_status_retries_briefly_for_completed_state(self):
        """A short bounded retry window keeps the real sandbox acceptance path deterministic."""
        scope = _scope()
        tool = GetDevTaskStatusTool(scope=scope)

        running_response = _mock_httpx_response(
            status_code=200,
            json_data={
                "id": "dt-001",
                "status": "running",
                "backend": "codex",
                "task_type": "modify_project_asset",
            },
        )
        awaiting_response = _mock_httpx_response(
            status_code=200,
            json_data={
                "id": "dt-001",
                "status": "awaiting_approval",
                "backend": "codex",
                "task_type": "modify_project_asset",
                "patch_manifest": {"changed_files": ["tracked.txt"]},
                "test_summary": {"summary": "1 passed, 0 failed"},
            },
        )

        client = MagicMock()
        client.get = AsyncMock(side_effect=[running_response, awaiting_response])
        ctx = MagicMock()
        ctx.__aenter__ = AsyncMock(return_value=client)
        ctx.__aexit__ = AsyncMock(return_value=None)

        with patch("hive.agent.tools.keeper_tools.httpx.AsyncClient", return_value=ctx):
            result = await tool.execute(task_id="dt-001")

        assert client.get.await_count == 2
        assert "awaiting_approval" in result
        assert "tracked.txt" in result


# ---------------------------------------------------------------------------
# Layer 1 — ApplyDevTaskPatchTool
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
class TestApplyDevTaskPatchTool:
    """Direct tool.execute() tests for ApplyDevTaskPatchTool."""

    async def test_apply_dev_task_patch_approved(self):
        scope = _scope()
        tool = ApplyDevTaskPatchTool(scope=scope)

        apply_response = _mock_httpx_response(
            status_code=200,
            json_data={
                "id": "dt-001",
                "status": "applied",
                "backend": "codex",
                "task_type": "modify_project_asset",
            },
        )
        ctx, client = _mock_httpx_client(apply_response)

        with patch("hive.agent.tools.keeper_tools.httpx.AsyncClient", return_value=ctx):
            result = await tool.execute(task_id="dt-001", approved=True, comment="LGTM")

        payload = client.post.call_args[1]["json"]
        assert payload["approved"] is True
        assert payload["comment"] == "LGTM"
        assert "dt-001" in result
        assert "applied" in result.lower()

    async def test_apply_dev_task_patch_rejected(self):
        scope = _scope()
        tool = ApplyDevTaskPatchTool(scope=scope)

        reject_response = _mock_httpx_response(
            status_code=200,
            json_data={
                "id": "dt-001",
                "status": "rejected",
                "backend": "codex",
                "task_type": "modify_project_asset",
            },
        )
        ctx, client = _mock_httpx_client(reject_response)

        with patch("hive.agent.tools.keeper_tools.httpx.AsyncClient", return_value=ctx):
            result = await tool.execute(task_id="dt-001", approved=False, comment="Too risky")

        payload = client.post.call_args[1]["json"]
        assert payload["approved"] is False
        assert "rejected" in result.lower()


# ---------------------------------------------------------------------------
# Layer 2 — Keeper tools against a real sandbox app
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_keeper_tools_drive_real_sandbox_app(tmp_path, monkeypatch: pytest.MonkeyPatch):
    scope = _scope()
    start_tool = StartDevTaskTool(scope=scope)
    status_tool = GetDevTaskStatusTool(scope=scope)
    apply_tool = ApplyDevTaskPatchTool(scope=scope)

    with real_sandbox_harness(tmp_path) as harness:
        transport = httpx.ASGITransport(app=harness.app)
        real_async_client = httpx.AsyncClient

        def _client_factory(*args, **kwargs):
            timeout = kwargs.get("timeout", 10.0)
            return real_async_client(
                transport=transport,
                base_url="http://sandbox.test",
                timeout=timeout,
            )

        monkeypatch.setenv("HIVE_SANDBOX_URL", "http://sandbox.test")
        with patch("hive.agent.tools.keeper_tools.httpx.AsyncClient", side_effect=_client_factory):
            start_result = await start_tool.execute(
                requested_by="auto-keeper",
                prompt="Update tracked.txt",
                target_paths=["tracked.txt"],
                acceptance_criteria=["tracked.txt is updated"],
                backend="codex",
                network_mode="disabled",
                workspace_path=str(harness.repo),
            )

            assert "Dev task task_1 is running" in start_result

            final_status = ""
            for _ in range(80):
                final_status = await status_tool.execute(task_id="task_1")
                if "awaiting_approval" in final_status:
                    break
                await asyncio.sleep(0.05)
            else:
                raise AssertionError(f"Dev task never reached awaiting_approval: {final_status}")

            assert "tracked.txt" in final_status
            assert "Patch is not applied yet" in final_status
            assert harness.repo.joinpath("tracked.txt").read_text(encoding="utf-8") == "before\n"

            apply_result = await apply_tool.execute(task_id="task_1", approved=True, comment="LGTM")

    assert "task_1" in apply_result
    assert "applied" in apply_result.lower()
    assert harness.repo.joinpath("tracked.txt").read_text(encoding="utf-8") == "after\n"


@pytest.mark.asyncio
async def test_keeper_tools_drive_relay_helper_sandbox_path(tmp_path, monkeypatch: pytest.MonkeyPatch):
    scope = _scope()
    start_tool = StartDevTaskTool(scope=scope)
    status_tool = GetDevTaskStatusTool(scope=scope)

    with real_sandbox_harness(tmp_path, coding_backend_mode="relay_helper") as harness:
        transport = httpx.ASGITransport(app=harness.app)
        real_async_client = httpx.AsyncClient

        def _client_factory(*args, **kwargs):
            timeout = kwargs.get("timeout", 10.0)
            return real_async_client(
                transport=transport,
                base_url="http://sandbox.test",
                timeout=timeout,
            )

        monkeypatch.setenv("HIVE_SANDBOX_URL", "http://sandbox.test")
        with patch("hive.agent.tools.keeper_tools.httpx.AsyncClient", side_effect=_client_factory):
            start_result = await start_tool.execute(
                requested_by="auto-keeper",
                prompt="Explain the release delta.",
                target_paths=[],
                acceptance_criteria=["Relay helper returns a gateway reply"],
                backend="codex",
                network_mode="disabled",
                workspace_path=str(harness.repo),
            )

            assert "Dev task task_1 is running" in start_result

            final_status = ""
            for _ in range(80):
                final_status = await status_tool.execute(task_id="task_1")
                if " is completed " in final_status or " is failed " in final_status:
                    break
                await asyncio.sleep(0.05)
            else:
                raise AssertionError(f"Relay helper dev task never completed: {final_status}")

    assert "failed" in final_status
    assert "backend codex" in final_status
    assert harness.relay_capture_path is not None
    captured = json.loads(harness.relay_capture_path.read_text(encoding="utf-8"))
    assert captured["url"] == "http://gateway.test/api/internal/llm-relay/chat"
    assert captured["headers"]["Authorization"] == "Bearer relay-task-token"
    assert captured["payload"]["model"] == "qwen3-max"
    assert captured["payload"]["max_tokens"] == 4096
    assert captured["payload"]["temperature"] == 0.3
    assert captured["payload"]["tools"] is None
    assert captured["payload"]["messages"] == [
        {
            "role": "user",
            "content": (
                "You are running non-interactively inside the task workspace.\n"
                "Apply the requested change directly in the workspace and stop once the edit is done.\n"
                "Do not only describe the action.\n"
                "Use shell or patch-editing actions to change files now.\n"
                "Do not stop after planning or explanation.\n"
                "Before finishing, make sure `git diff --name-only` shows a reviewable change.\n"
                "Acceptance criteria:\n"
                "- Relay helper returns a gateway reply\n\n"
                "Requested task:\n"
                "Explain the release delta."
            ),
        }
    ]


# ---------------------------------------------------------------------------
# Layer 3 — agent.run() against a real sandbox app
# ---------------------------------------------------------------------------


def _dev_task_full_script(*, workspace_path: str):
    return [
        tool_response(
            (
                "start_dev_task",
                {
                    "requested_by": "pm_keeper",
                    "prompt": "Update tracked.txt",
                    "target_paths": ["tracked.txt"],
                    "acceptance_criteria": ["tracked.txt is updated"],
                    "backend": "codex",
                    "network_mode": "disabled",
                    "workspace_path": workspace_path,
                },
            )
        ),
        tool_response(("get_dev_task_status", {"task_id": "task_1"})),
        tool_response(("get_dev_task_status", {"task_id": "task_1"})),
        tool_response(("get_dev_task_status", {"task_id": "task_1"})),
        tool_response(("get_dev_task_status", {"task_id": "task_1"})),
        tool_response(("get_dev_task_status", {"task_id": "task_1"})),
        tool_response(("notify_pm", {"message": "Dev Task task_1 ready for PM review."})),
        tool_response(("apply_dev_task_patch", {"task_id": "task_1", "approved": True, "comment": "LGTM"})),
        text_response("Patch applied. Fix complete."),
    ]


def _presentation_dev_task_script(*, workspace_path: str):
    return [
        tool_response(
            (
                "start_dev_task",
                {
                    "requested_by": "pm_keeper",
                    "prompt": (
                        "Create the governed launch review presentation in the workspace and stop at review "
                        "with a reviewable PPTX deliverable."
                    ),
                    "task_type": "build_presentation",
                    "recipe_id": "recipe.presentation_authoring",
                    "execution_profile_id": "profile.presentation_deck_builder",
                    "target_paths": ["deliverables/launch-review.pptx"],
                    "acceptance_criteria": [
                        "deliverables/launch-review.pptx exists",
                        "python scripts/validate_launch_deck.py exits 0",
                    ],
                    "backend": "codex",
                    "network_mode": "disabled",
                    "workspace_path": workspace_path,
                },
            )
        ),
        tool_response(("get_dev_task_status", {"task_id": "task_1"})),
        tool_response(("get_dev_task_status", {"task_id": "task_1"})),
        tool_response(("get_dev_task_status", {"task_id": "task_1"})),
        tool_response(("notify_pm", {"message": "Presentation task task_1 ready for PM review."})),
        text_response("Presentation task ready for review."),
    ]


@pytest.mark.asyncio
class TestDevTaskLifecycleIntegration:
    """Full dev task lifecycle via agent.run() and a real sandbox-backed app."""

    async def test_dev_task_lifecycle_against_real_sandbox(
        self,
        agent_factory,
        tmp_path,
        monkeypatch: pytest.MonkeyPatch,
    ):
        with real_sandbox_harness(tmp_path) as harness:
            transport = httpx.ASGITransport(app=harness.app)
            real_async_client = httpx.AsyncClient

            def _client_factory(*args, **kwargs):
                timeout = kwargs.get("timeout", 10.0)
                return real_async_client(
                    transport=transport,
                    base_url="http://sandbox.test",
                    timeout=timeout,
                )

            monkeypatch.setenv("HIVE_SANDBOX_URL", "http://sandbox.test")
            agent, provider = agent_factory(
                role="keeper",
                project_id="test_proj",
                tools=["start_dev_task", "get_dev_task_status", "apply_dev_task_patch", "notify_pm"],
                llm_script=_dev_task_full_script(workspace_path=str(harness.repo)),
            )
            disable_runtime_tool_approvals(agent)

            with (
                patch("hive.agent.tools.keeper_tools.httpx.AsyncClient", side_effect=_client_factory),
                patch.object(agent.tools._validator, "validate", return_value=(True, "")),
            ):
                result = await agent.run("Fix the skill path bug")

        assert result == "Patch applied. Fix complete."
        assert harness.repo.joinpath("tracked.txt").read_text(encoding="utf-8") == "after\n"
        assert harness.store.tasks is not None
        task = harness.store.tasks["task_1"]
        assert task.status == "applied"
        assert isinstance(task.result_summary, str)
        assert "completed successfully" in task.result_summary.lower()
        assert task.patch_manifest is not None
        assert task.patch_manifest["changed_files"] == ["tracked.txt"]
        assert harness.store.events is not None
        event_types = [event.event_type for event in harness.store.events["task_1"]]
        assert event_types == ["created", "running", "awaiting_approval", "applied"]
        assert len(provider.call_log) == 9

    async def test_presentation_request_starts_recipe_bound_dev_task(
        self,
        agent_factory,
        tmp_path,
        monkeypatch: pytest.MonkeyPatch,
    ):
        with real_sandbox_harness(
            tmp_path,
            tracked_file="deliverables/launch-review.pptx",
            initial_text="placeholder\n",
            updated_text="reviewable deck placeholder\n",
        ) as harness:
            transport = httpx.ASGITransport(app=harness.app)
            real_async_client = httpx.AsyncClient

            def _client_factory(*args, **kwargs):
                timeout = kwargs.get("timeout", 10.0)
                return real_async_client(
                    transport=transport,
                    base_url="http://sandbox.test",
                    timeout=timeout,
                )

            monkeypatch.setenv("HIVE_SANDBOX_URL", "http://sandbox.test")
            agent, provider = agent_factory(
                role="keeper",
                project_id="test_proj",
                tools=["start_dev_task", "get_dev_task_status", "notify_pm"],
                llm_script=_presentation_dev_task_script(workspace_path=str(harness.repo)),
            )

            with (
                patch("hive.agent.tools.keeper_tools.httpx.AsyncClient", side_effect=_client_factory),
                patch.object(agent.tools._validator, "validate", return_value=(True, "")),
            ):
                result = await agent.run("Please create a launch review slide deck in PPTX format.")

        assert result == "Presentation task ready for review."
        assert harness.store.tasks is not None
        task = harness.store.tasks["task_1"]
        assert task.status == "awaiting_approval"
        assert task.task_type == "build_presentation"
        assert task.recipe_id == "recipe.presentation_authoring"
        assert task.execution_profile_id == "profile.presentation_deck_builder"
        assert task.target_paths == ["deliverables/launch-review.pptx"]
        assert task.acceptance_criteria == [
            "deliverables/launch-review.pptx exists",
            "python scripts/validate_launch_deck.py exits 0",
        ]
        assert harness.store.events is not None
        event_types = [event.event_type for event in harness.store.events["task_1"]]
        assert event_types == ["created", "running", "awaiting_approval"]
        assert len(provider.call_log) == 6
