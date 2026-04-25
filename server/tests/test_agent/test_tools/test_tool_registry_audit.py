"""Regression tests for ToolRegistry._after_tool_call audit record — Issue #40-a.

Verifies that every NOTIFY_PM_TOOLS call writes an agent_changes row so the
Dashboard Audit Log is populated after Keeper tool executions.
"""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hive.agent.scope import AgentScope
from hive.agent.tools.registry import ToolRegistry


def _scope(project_id: str = "proj_audit") -> AgentScope:
    return AgentScope(project_id=project_id, agent_id=f"keeper:{project_id}")


def _fake_session_factory(mock_session: AsyncMock | None = None):
    """Async context-manager factory returning a mock session."""
    if mock_session is None:
        mock_session = AsyncMock()

    @asynccontextmanager
    async def factory():
        yield mock_session

    return factory


def _make_tool_call(name: str, arguments: dict | None = None):
    tc = MagicMock()
    tc.name = name
    tc.id = f"tc_{name}"
    tc.arguments = arguments or {}
    return tc


# ---------------------------------------------------------------------------
# Failing test: _after_tool_call must write agent_changes row
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_after_tool_call_writes_agent_changes_for_notify_pm_tools():
    """_after_tool_call inserts one agent_changes row for each NOTIFY_PM_TOOLS call.

    Regression #40-a: before the fix, _after_tool_call only sent a PM notification
    but never wrote to agent_changes, leaving the Audit Log permanently empty.
    """
    scope = _scope()
    mock_session = AsyncMock()
    factory = _fake_session_factory(mock_session)

    registry = ToolRegistry(
        tool_names=[],
        scope=scope,
        session_factory=factory,
    )

    call = _make_tool_call("create_scout", {"group_id": "oc_test", "group_name": "T"})
    result = {"role": "tool", "tool_use_id": "tc_create_scout", "content": "Scout created"}

    # Patch ScopedDB.insert so we can verify it was called
    with patch("hive.agent.tools.registry.ScopedDB") as mock_scoped_db_cls:
        mock_db_instance = AsyncMock()
        mock_scoped_db_cls.return_value = mock_db_instance

        await registry._after_tool_call(call, result)

    # _after_tool_call now writes: agent_metrics (always) + agent_changes (NOTIFY_PM_TOOLS only)
    all_calls = mock_db_instance.insert.call_args_list
    tables_written = [c.args[0] for c in all_calls]
    assert "agent_changes" in tables_written, (
        f"Expected insert into 'agent_changes', got: {tables_written}"
    )
    changes_call = next(c for c in all_calls if c.args[0] == "agent_changes")
    kwargs = changes_call.kwargs
    assert kwargs.get("triggered_by") == "keeper"
    assert "create_scout" in kwargs.get("description", "")


def test_skill_evolution_keeper_tools_are_audited_as_notify_pm_tools():
    registry = ToolRegistry(tool_names=[], scope=_scope())
    assert {
        "delegate_task",
        "wait_for_delegation",
        "list_delegations",
        "close_delegation",
        "upsert_draft",
        "evaluate_draft",
        "promote_draft",
        "propose_installed_skill_edit",
        "install_keeper_skill",
        "remove_keeper_skill",
        "remove_skill",
        "upgrade_keeper_skill",
        "upgrade_skill",
    }.issubset(registry.NOTIFY_PM_TOOLS)


@pytest.mark.asyncio
async def test_after_tool_call_audits_delegation_tools_via_runtime_policy_notify_set():
    scope = _scope()
    factory = _fake_session_factory()
    registry = ToolRegistry(tool_names=[], scope=scope, session_factory=factory)

    call = _make_tool_call("delegate_task", {"task": "Draft changelog", "worker_profile": "explorer"})
    result = {"role": "tool", "content": "Delegation completed: task_id=task_1."}

    with patch("hive.agent.tools.registry.ScopedDB") as mock_scoped_db_cls:
        mock_db_instance = AsyncMock()
        mock_scoped_db_cls.return_value = mock_db_instance

        await registry._after_tool_call(call, result)

    changes_call = next(
        c for c in mock_db_instance.insert.call_args_list if c.args[0] == "agent_changes"
    )
    assert "delegate_task" in changes_call.kwargs["description"]


@pytest.mark.asyncio
async def test_after_tool_call_writes_capability_audit_for_capability_aware_tool():
    """Non-notify tools with capability bindings should still emit usage audit rows."""
    scope = _scope()
    factory = _fake_session_factory()

    registry = ToolRegistry(tool_names=[], scope=scope, session_factory=factory)

    call = _make_tool_call("query_data", {"query_type": "signal_count"})
    result = {"role": "tool", "content": "Total: 0"}

    with patch("hive.agent.tools.registry.ScopedDB") as mock_scoped_db_cls:
        mock_db_instance = AsyncMock()
        mock_scoped_db_cls.return_value = mock_db_instance

        await registry._after_tool_call(call, result)

    changes_call = next(
        c for c in mock_db_instance.insert.call_args_list if c.args[0] == "agent_changes"
    )
    assert changes_call.kwargs["change_type"] == "capability_usage"
    assert "core.data.query" in changes_call.kwargs["description"]
    payload = json.loads(changes_call.kwargs["diff_content"])
    assert payload["audit_kind"] == "capability_usage"
    assert payload["tool"] == "query_data"
    assert payload["capability_ids"] == ["core.data.query"]


@pytest.mark.asyncio
async def test_after_tool_call_writes_capability_audit_for_browser_tool() -> None:
    scope = _scope()
    factory = _fake_session_factory()
    registry = ToolRegistry(tool_names=[], scope=scope, session_factory=factory)

    call = _make_tool_call("browser_snapshot", {"session_id": "sess_1"})
    result = {"role": "tool", "content": '{"session_id":"sess_1","snapshot":{"snapshot_id":"snap-1"}}'}

    with patch("hive.agent.tools.registry.ScopedDB") as mock_scoped_db_cls:
        mock_db_instance = AsyncMock()
        mock_scoped_db_cls.return_value = mock_db_instance

        await registry._after_tool_call(call, result)

    changes_call = next(
        c for c in mock_db_instance.insert.call_args_list if c.args[0] == "agent_changes"
    )
    payload = json.loads(changes_call.kwargs["diff_content"])
    assert payload["tool"] == "browser_snapshot"
    assert payload["capability_ids"] == ["web.browser.page.read"]


@pytest.mark.asyncio
async def test_after_tool_call_skips_audit_when_no_session_factory():
    """_after_tool_call gracefully skips audit write when session_factory is None."""
    scope = _scope()
    registry = ToolRegistry(tool_names=[], scope=scope)  # no session_factory

    call = _make_tool_call("create_scout")
    result = {"role": "tool", "content": "Scout created"}

    # Should not raise even without a session_factory
    with patch("hive.agent.tools.registry.ScopedDB") as mock_scoped_db_cls:
        mock_db_instance = AsyncMock()
        mock_scoped_db_cls.return_value = mock_db_instance

        await registry._after_tool_call(call, result)

    mock_db_instance.insert.assert_not_awaited()


@pytest.mark.asyncio
async def test_execute_notify_pm_uses_notification_plugin_and_writes_audit():
    """Explicit notify_pm tool calls should use the injected notification plugin."""
    scope = _scope()
    factory = _fake_session_factory()
    notification = MagicMock()
    notification.notify_pm = AsyncMock()

    registry = ToolRegistry(
        tool_names=["notify_pm"],
        scope=scope,
        session_factory=factory,
        notification=notification,
    )
    call = _make_tool_call("notify_pm", {"message": "Pipeline alert"})

    with patch("hive.agent.tools.registry.ScopedDB") as mock_scoped_db_cls:
        mock_db_instance = AsyncMock()
        mock_db_instance.query = AsyncMock(return_value=[])
        mock_scoped_db_cls.return_value = mock_db_instance

        envelopes = await registry.execute_envelopes([call])

    notification.notify_pm.assert_awaited_once_with("proj_audit", "Pipeline alert")
    assert envelopes[0].content.startswith("Notification sent to PM:")

    changes_call = next(
        c for c in mock_db_instance.insert.call_args_list if c.args[0] == "agent_changes"
    )
    payload = json.loads(changes_call.kwargs["diff_content"])
    assert payload["tool"] == "notify_pm"
    assert payload["message"] == "Pipeline alert"
    assert changes_call.kwargs["status"] == "applied"


@pytest.mark.asyncio
async def test_execute_notify_pm_audit_keeps_full_message_in_description():
    """notify_pm audit rows should preserve the full PM message for dashboard review."""
    scope = _scope()
    factory = _fake_session_factory()
    registry = ToolRegistry(
        tool_names=["notify_pm"],
        scope=scope,
        session_factory=factory,
    )
    message = (
        'Request: Create and install a web search skill using the Tavily API for the '
        '"Xiaomi Auto Sentiment Monitor" project. This would enable real-time fetching '
        "for sentiment lookups and daily monitoring digests."
    )
    call = _make_tool_call("notify_pm", {"message": message})

    with patch("hive.agent.tools.registry.ScopedDB") as mock_scoped_db_cls:
        mock_db_instance = AsyncMock()
        mock_db_instance.query = AsyncMock(return_value=[])
        mock_scoped_db_cls.return_value = mock_db_instance

        await registry.execute_envelopes([call])

    changes_call = next(
        c for c in mock_db_instance.insert.call_args_list if c.args[0] == "agent_changes"
    )
    assert changes_call.kwargs["description"] == (
        "notify_pm: [PM notification logged — no plugin configured]: "
        f"{message}"
    )
    assert len(changes_call.kwargs["description"]) > 200


@pytest.mark.asyncio
async def test_execute_notify_pm_suppresses_duplicate_alert_from_prior_run():
    """Matching prior notify_pm audit rows suppress unchanged alerts across runs."""
    scope = _scope()
    factory = _fake_session_factory()
    notification = MagicMock()
    notification.notify_pm = AsyncMock()

    registry = ToolRegistry(
        tool_names=["notify_pm"],
        scope=scope,
        session_factory=factory,
        notification=notification,
    )
    call = _make_tool_call(
        "notify_pm",
        {"message": "Keeper Checklist Alert: deployment plugin missing"},
    )
    fingerprint = registry._notify_pm_fingerprint(call.arguments["message"])
    prior_row = {
        "id": 9,
        "created_at": datetime(2026, 4, 9, 9, 0, 0),
        "status": "applied",
        "diff_content": json.dumps(
            {
                "tool": "notify_pm",
                "message": call.arguments["message"],
                "message_fingerprint": fingerprint,
                "issue_key": registry._notify_pm_issue_key(call.arguments["message"]),
            }
        ),
    }

    with patch("hive.agent.tools.registry.ScopedDB") as mock_scoped_db_cls:
        mock_db_instance = AsyncMock()
        mock_db_instance.query = AsyncMock(return_value=[prior_row])
        mock_scoped_db_cls.return_value = mock_db_instance

        envelopes = await registry.execute_envelopes([call])

    notification.notify_pm.assert_not_awaited()
    assert "Duplicate alert suppressed" in envelopes[0].content

    changes_call = next(
        c for c in mock_db_instance.insert.call_args_list if c.args[0] == "agent_changes"
    )
    assert changes_call.kwargs["status"] == "suppressed"


@pytest.mark.asyncio
async def test_execute_notify_pm_allows_new_alert_state_after_prior_run():
    """A different notify_pm message should still be delivered after prior alerts."""
    scope = _scope()
    factory = _fake_session_factory()
    notification = MagicMock()
    notification.notify_pm = AsyncMock()

    registry = ToolRegistry(
        tool_names=["notify_pm"],
        scope=scope,
        session_factory=factory,
        notification=notification,
    )
    call = _make_tool_call(
        "notify_pm",
        {"message": "Keeper Checklist Alert: deployment plugin restored; pipeline healthy"},
    )
    prior_row = {
        "id": 8,
        "created_at": datetime(2026, 4, 9, 8, 0, 0),
        "status": "applied",
        "diff_content": json.dumps(
            {
                "tool": "notify_pm",
                "message": "Keeper Checklist Alert: deployment plugin missing",
                "message_fingerprint": registry._notify_pm_fingerprint(
                    "Keeper Checklist Alert: deployment plugin missing"
                ),
                "issue_key": registry._notify_pm_issue_key(
                    "Keeper Checklist Alert: deployment plugin missing"
                ),
            }
        ),
    }

    with patch("hive.agent.tools.registry.ScopedDB") as mock_scoped_db_cls:
        mock_db_instance = AsyncMock()
        mock_db_instance.query = AsyncMock(return_value=[prior_row])
        mock_scoped_db_cls.return_value = mock_db_instance

        envelopes = await registry.execute_envelopes([call])

    notification.notify_pm.assert_awaited_once_with(
        "proj_audit",
        "Keeper Checklist Alert: deployment plugin restored; pipeline healthy",
    )
    assert envelopes[0].content.startswith("Notification sent to PM:")


@pytest.mark.asyncio
async def test_execute_notify_pm_suppresses_same_issue_when_only_counts_change():
    """Numeric drift in alert text should not create a new PM notification."""
    scope = _scope()
    factory = _fake_session_factory()
    notification = MagicMock()
    notification.notify_pm = AsyncMock()

    registry = ToolRegistry(
        tool_names=["notify_pm"],
        scope=scope,
        session_factory=factory,
        notification=notification,
    )
    prior_message = "Keeper Checklist Alert: deployment plugin missing after 478 checks"
    current_message = "Keeper Checklist Alert: deployment plugin missing after 499 checks"
    prior_row = {
        "id": 10,
        "created_at": datetime(2026, 4, 9, 10, 0, 0),
        "status": "applied",
        "diff_content": json.dumps(
            {
                "tool": "notify_pm",
                "message": prior_message,
                "message_fingerprint": registry._notify_pm_fingerprint(prior_message),
                "issue_key": registry._notify_pm_issue_key(prior_message),
            }
        ),
    }

    with patch("hive.agent.tools.registry.ScopedDB") as mock_scoped_db_cls:
        mock_db_instance = AsyncMock()
        mock_db_instance.query = AsyncMock(return_value=[prior_row])
        mock_scoped_db_cls.return_value = mock_db_instance

        envelopes = await registry.execute_envelopes(
            [_make_tool_call("notify_pm", {"message": current_message})]
        )

    notification.notify_pm.assert_not_awaited()
    assert "Duplicate alert suppressed" in envelopes[0].content


@pytest.mark.asyncio
async def test_execute_notify_pm_suppresses_first_repeat_in_same_registry_run():
    """Once an issue is alerted successfully, the next same-issue alert suppresses immediately."""
    scope = _scope()
    factory = _fake_session_factory()
    notification = MagicMock()
    notification.notify_pm = AsyncMock()

    registry = ToolRegistry(
        tool_names=["notify_pm"],
        scope=scope,
        session_factory=factory,
        notification=notification,
    )
    first_message = (
        "Keeper Checklist Alert: deployment plugin missing after 762nd check without resolution"
    )
    second_message = (
        "Keeper Checklist Alert: deployment plugin missing after 763rd check without resolution"
    )

    with patch("hive.agent.tools.registry.ScopedDB") as mock_scoped_db_cls:
        mock_db_instance = AsyncMock()
        mock_db_instance.query = AsyncMock(return_value=[])
        mock_scoped_db_cls.return_value = mock_db_instance

        first = await registry.execute_envelopes(
            [_make_tool_call("notify_pm", {"message": first_message})]
        )
        second = await registry.execute_envelopes(
            [_make_tool_call("notify_pm", {"message": second_message})]
        )

    notification.notify_pm.assert_awaited_once_with("proj_audit", first_message)
    assert first[0].content.startswith("Notification sent to PM:")
    assert "Duplicate alert suppressed" in second[0].content


@pytest.mark.asyncio
async def test_execute_notify_pm_allows_issue_to_recur_after_resolution():
    """A later state-change notification should allow the original issue to alert again."""
    scope = _scope()
    factory = _fake_session_factory()
    notification = MagicMock()
    notification.notify_pm = AsyncMock()

    registry = ToolRegistry(
        tool_names=["notify_pm"],
        scope=scope,
        session_factory=factory,
        notification=notification,
    )
    missing_message = "Keeper Checklist Alert: deployment plugin missing after 762 checks"
    healthy_message = "Keeper Checklist Alert: deployment plugin restored; pipeline healthy"

    with patch("hive.agent.tools.registry.ScopedDB") as mock_scoped_db_cls:
        mock_db_instance = AsyncMock()
        mock_db_instance.query = AsyncMock(return_value=[])
        mock_scoped_db_cls.return_value = mock_db_instance

        first = await registry.execute_envelopes(
            [_make_tool_call("notify_pm", {"message": missing_message})]
        )
        resolved = await registry.execute_envelopes(
            [_make_tool_call("notify_pm", {"message": healthy_message})]
        )
        repeated = await registry.execute_envelopes(
            [_make_tool_call("notify_pm", {"message": missing_message})]
        )

    assert first[0].content.startswith("Notification sent to PM:")
    assert resolved[0].content.startswith("Notification sent to PM:")
    assert repeated[0].content.startswith("Notification sent to PM:")
    assert notification.notify_pm.await_count == 3
