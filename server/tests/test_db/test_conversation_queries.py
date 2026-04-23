"""Tests for conversation session/message query helpers."""

from __future__ import annotations

from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest

from hive.db.queries import (
    AgentRunWithUsage,
    CapabilityBundleAssignmentRecord,
    ConversationMessagePageRows,
    ExtensionAssignmentRecord,
    SessionPolicy,
    append_conversation_message,
    choose_conversation_session,
    get_agent_run,
    get_agent_session_summary,
    get_conversation_message,
    get_session_policy,
    get_tool_artifact,
    list_agent_memory_entries,
    list_agent_run_events,
    list_agent_runs,
    list_conversation_message_page,
    list_conversation_messages,
    list_conversation_sessions,
    list_effective_capability_bundle_assignments,
    list_effective_extension_assignments,
    list_tool_artifacts,
    map_run_ids_for_trace_ids,
    upsert_agent_session_summary,
)


def _make_session() -> AsyncMock:
    session = AsyncMock()
    session.add = MagicMock()
    session.flush = AsyncMock()
    session.execute = AsyncMock()
    session.commit = AsyncMock()
    return session


def _session_row(**overrides):
    row = MagicMock()
    row.id = overrides.get("id", "sess_1")
    row.project_id = overrides.get("project_id", "proj_1")
    row.agent_id = overrides.get("agent_id", "keeper:proj_1")
    row.agent_role = overrides.get("agent_role", "keeper")
    row.source = overrides.get("source", "feishu_private")
    row.counterparty_id = overrides.get("counterparty_id", "ou_pm")
    row.counterparty_name = overrides.get("counterparty_name", "PM")
    row.group_id = overrides.get("group_id")
    row.status = overrides.get("status", "active")
    row.message_count = overrides.get("message_count", 2)
    row.started_at = overrides.get("started_at", datetime(2026, 4, 1, 8, 0, 0))
    row.last_message_at = overrides.get("last_message_at", datetime(2026, 4, 1, 8, 5, 0))
    row.last_trace_id = overrides.get("last_trace_id", "trace_1")
    row.created_at = overrides.get("created_at", datetime(2026, 4, 1, 8, 0, 0))
    return row


def _message_row(**overrides):
    row = MagicMock()
    row.id = overrides.get("id", "msg_1")
    row.session_id = overrides.get("session_id", "sess_1")
    row.project_id = overrides.get("project_id", "proj_1")
    row.agent_id = overrides.get("agent_id", "keeper:proj_1")
    row.trace_id = overrides.get("trace_id", "trace_1")
    row.role = overrides.get("role", "user")
    row.sender_id = overrides.get("sender_id", "ou_pm")
    row.sender_name = overrides.get("sender_name", "PM")
    row.content_text = overrides.get("content_text", "hello")
    row.content_json = overrides.get("content_json", {})
    row.message_source_id = overrides.get("message_source_id", "om_1")
    row.created_at = overrides.get("created_at", datetime(2026, 4, 1, 8, 0, 0))
    return row


def _summary_row(**overrides):
    row = MagicMock()
    row.id = overrides.get("id", "sum_1")
    row.session_id = overrides.get("session_id", "sess_1")
    row.project_id = overrides.get("project_id", "proj_1")
    row.agent_id = overrides.get("agent_id", "keeper:proj_1")
    row.summary_text = overrides.get("summary_text", "- Continue investigating runtime state")
    row.message_count = overrides.get("message_count", 5)
    row.refreshed_at = overrides.get("refreshed_at", datetime(2026, 4, 1, 8, 10, 0))
    return row


def _tool_artifact_row(**overrides):
    row = MagicMock()
    row.id = overrides.get("id", "artifact_1")
    row.run_id = overrides.get("run_id", "run_1")
    row.trace_id = overrides.get("trace_id", "trace_1")
    row.project_id = overrides.get("project_id", "proj_1")
    row.agent_id = overrides.get("agent_id", "keeper:proj_1")
    row.tool_use_id = overrides.get("tool_use_id", "call_1")
    row.tool_name = overrides.get("tool_name", "run_skill")
    row.execution_context = overrides.get("execution_context", "skill")
    row.execution_name = overrides.get("execution_name", "intent-classifier")
    row.artifact_class = overrides.get("artifact_class", "text_blob")
    row.summary_text = overrides.get("summary_text", "[Tool output compacted]")
    row.full_content = overrides.get("full_content", '{"result": "ok"}')
    row.raw_size_chars = overrides.get("raw_size_chars", 2400)
    row.content_sha256 = overrides.get("content_sha256", "abc123")
    row.extra = overrides.get("extra", {"summary_chars": 120})
    row.created_at = overrides.get("created_at", datetime(2026, 4, 1, 8, 11, 0))
    return row


def _memory_entry_row(**overrides):
    row = MagicMock()
    row.id = overrides.get("id", "mem_1")
    row.project_id = overrides.get("project_id", "proj_1")
    row.agent_id = overrides.get("agent_id", "keeper:proj_1")
    row.run_id = overrides.get("run_id", "run_1")
    row.session_id = overrides.get("session_id", "sess_1")
    row.trace_id = overrides.get("trace_id", "trace_1")
    row.source_event = overrides.get("source_event", "save_on_release")
    row.storage_path = overrides.get("storage_path", "projects/proj_1/memory/2026-04-01.md")
    row.content_text = overrides.get("content_text", "Customer prefers weekly summaries.")
    row.content_hash = overrides.get("content_hash", "deadbeef")
    row.extra = overrides.get("extra", {"message_count": 8})
    row.created_at = overrides.get("created_at", datetime(2026, 4, 1, 8, 12, 0))
    return row


def _extension_assignment_row(**overrides):
    row = MagicMock()
    row.project_id = overrides.get("project_id", "proj_1")
    row.extension_id = overrides.get("extension_id", "bundle.prompt.eval")
    row.version = overrides.get("version", "1.2.3")
    row.assignment_type = overrides.get("assignment_type", "project")
    row.agent_id = overrides.get("agent_id", "")
    row.enabled = overrides.get("enabled", True)
    row.assigned_by = overrides.get("assigned_by", "admin")
    row.assigned_at = overrides.get("assigned_at", datetime(2026, 4, 1, 8, 13, 0))
    return row


def _capability_bundle_assignment_row(**overrides):
    row = MagicMock()
    row.project_id = overrides.get("project_id", "proj_1")
    row.bundle_id = overrides.get("bundle_id", "bundle.prompt.eval")
    row.assignment_type = overrides.get("assignment_type", "project")
    row.agent_id = overrides.get("agent_id", "")
    row.assigned_by = overrides.get("assigned_by", "admin")
    row.assigned_at = overrides.get("assigned_at", datetime(2026, 4, 1, 8, 14, 0))
    return row


def _scalar_result(rows: list[object]) -> MagicMock:
    result = MagicMock()
    result.scalars.return_value.all.return_value = rows
    result.scalars.return_value.first.return_value = rows[0] if rows else None
    return result


@pytest.mark.asyncio
async def test_choose_conversation_session_reuses_recent_active_session():
    db = _make_session()
    existing = _session_row()
    db.execute.return_value = _scalar_result([existing])

    result = await choose_conversation_session(
        db,
        project_id="proj_1",
        agent_id="keeper:proj_1",
        agent_role="keeper",
        source="feishu_private",
        counterparty_id="ou_pm",
        counterparty_name="PM",
        group_id=None,
        manual_reset=False,
        now=datetime(2026, 4, 1, 8, 30, 0),
    )

    assert result.id == "sess_1"
    db.add.assert_not_called()


@pytest.mark.asyncio
async def test_choose_conversation_session_rotates_on_inactivity():
    db = _make_session()
    existing = _session_row(last_message_at=datetime(2026, 4, 1, 0, 0, 0))
    db.execute.return_value = _scalar_result([existing])

    result = await choose_conversation_session(
        db,
        project_id="proj_1",
        agent_id="keeper:proj_1",
        agent_role="keeper",
        source="feishu_private",
        counterparty_id="ou_pm",
        counterparty_name="PM",
        group_id=None,
        manual_reset=False,
        now=datetime(2026, 4, 1, 8, 30, 0),
    )

    assert result is not existing
    assert existing.status == "rotated"
    db.add.assert_called_once_with(result)
    db.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_choose_conversation_session_rotates_on_manual_reset():
    db = _make_session()
    existing = _session_row()
    db.execute.return_value = _scalar_result([existing])

    result = await choose_conversation_session(
        db,
        project_id="proj_1",
        agent_id="keeper:proj_1",
        agent_role="keeper",
        source="feishu_private",
        counterparty_id="ou_pm",
        counterparty_name="PM",
        group_id=None,
        manual_reset=True,
        now=datetime(2026, 4, 1, 8, 30, 0),
    )

    assert result is not existing
    assert existing.status == "manual_reset"


@pytest.mark.asyncio
async def test_append_conversation_message_updates_session_counters():
    db = _make_session()
    convo = _session_row(message_count=3, last_message_at=datetime(2026, 4, 1, 8, 5, 0))

    msg = await append_conversation_message(
        db,
        conversation=convo,
        project_id="proj_1",
        agent_id="keeper:proj_1",
        trace_id="trace_2",
        role="assistant",
        content_text="reply",
        sender_id=None,
        sender_name="Keeper",
        message_source_id=None,
        now=datetime(2026, 4, 1, 8, 6, 0),
    )

    assert convo.message_count == 4
    assert convo.last_trace_id == "trace_2"
    assert convo.last_message_at == datetime(2026, 4, 1, 8, 6, 0)
    assert msg.content_text == "reply"
    db.add.assert_called_once_with(msg)
    db.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_list_conversation_sessions_returns_rows():
    db = _make_session()
    row = _session_row()
    db.execute.return_value = _scalar_result([row])

    rows = await list_conversation_sessions(db, project_id="proj_1", limit=20)

    assert len(rows) == 1
    assert rows[0].id == "sess_1"


@pytest.mark.asyncio
async def test_list_conversation_sessions_applies_offset():
    db = _make_session()
    row = _session_row()
    db.execute.return_value = _scalar_result([row])

    await list_conversation_sessions(db, project_id="proj_1", limit=20, offset=40)

    statement = db.execute.await_args.args[0]
    compiled = str(statement.compile(compile_kwargs={"literal_binds": True}))
    assert "OFFSET 40" in compiled


@pytest.mark.asyncio
async def test_list_conversation_messages_returns_rows():
    db = _make_session()
    row = _message_row()
    db.execute.return_value = _scalar_result([row])

    rows = await list_conversation_messages(db, project_id="proj_1", session_id="sess_1")

    assert len(rows) == 1
    assert rows[0].id == "msg_1"


@pytest.mark.asyncio
async def test_get_conversation_message_returns_row():
    db = _make_session()
    row = _message_row()
    db.execute.return_value = _scalar_result([row])

    result = await get_conversation_message(
        db,
        project_id="proj_1",
        session_id="sess_1",
        message_id="msg_1",
    )

    assert result is row


@pytest.mark.asyncio
async def test_list_conversation_message_page_returns_latest_slice_in_ascending_order():
    db = _make_session()
    newest = _message_row(id="msg_3", created_at=datetime(2026, 4, 1, 8, 3, 0))
    middle = _message_row(id="msg_2", created_at=datetime(2026, 4, 1, 8, 2, 0))
    oldest = _message_row(id="msg_1", created_at=datetime(2026, 4, 1, 8, 1, 0))
    db.execute.return_value = _scalar_result([newest, middle, oldest])

    page = await list_conversation_message_page(
        db,
        project_id="proj_1",
        session_id="sess_1",
        limit=2,
    )

    assert isinstance(page, ConversationMessagePageRows)
    assert page.has_more_before is True
    assert [row.id for row in page.messages] == ["msg_2", "msg_3"]


@pytest.mark.asyncio
async def test_list_conversation_message_page_applies_before_cursor():
    db = _make_session()
    anchor = _message_row(id="msg_3", created_at=datetime(2026, 4, 1, 8, 3, 0))
    older_two = _message_row(id="msg_2", created_at=datetime(2026, 4, 1, 8, 2, 0))
    older_one = _message_row(id="msg_1", created_at=datetime(2026, 4, 1, 8, 1, 0))
    db.execute.side_effect = [
        _scalar_result([anchor]),
        _scalar_result([older_two, older_one]),
    ]

    page = await list_conversation_message_page(
        db,
        project_id="proj_1",
        session_id="sess_1",
        limit=2,
        before_message_id="msg_3",
    )

    assert page.has_more_before is False
    assert [row.id for row in page.messages] == ["msg_1", "msg_2"]

    statement = db.execute.await_args_list[1].args[0]
    compiled = str(statement.compile(compile_kwargs={"literal_binds": True}))
    assert "conversation_messages.created_at < '2026-04-01 08:03:00'" in compiled
    assert "conversation_messages.id < 'msg_3'" in compiled


@pytest.mark.asyncio
async def test_map_run_ids_for_trace_ids_returns_mapping():
    db = _make_session()
    result = MagicMock()
    result.__iter__ = MagicMock(return_value=iter([("trace_1", "run_1"), ("trace_2", "run_2")]))
    db.execute.return_value = result

    mapping = await map_run_ids_for_trace_ids(
        db,
        project_id="proj_1",
        trace_ids=["trace_1", "trace_2"],
    )

    assert mapping == {"trace_1": "run_1", "trace_2": "run_2"}


@pytest.mark.asyncio
async def test_get_agent_session_summary_returns_row():
    db = _make_session()
    row = _summary_row()
    db.execute.return_value = _scalar_result([row])

    result = await get_agent_session_summary(
        db,
        project_id="proj_1",
        agent_id="keeper:proj_1",
        session_id="sess_1",
    )

    assert result is row


@pytest.mark.asyncio
async def test_upsert_agent_session_summary_updates_existing_row():
    db = _make_session()
    row = _summary_row(summary_text="- Old summary")
    db.execute.return_value = _scalar_result([row])

    result = await upsert_agent_session_summary(
        db,
        project_id="proj_1",
        agent_id="keeper:proj_1",
        session_id="sess_1",
        summary_text="- New summary",
        message_count=9,
        refreshed_at=datetime(2026, 4, 1, 8, 20, 0),
    )

    assert result is row
    assert row.summary_text == "- New summary"
    assert row.message_count == 9
    db.add.assert_not_called()
    db.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_upsert_agent_session_summary_creates_row_when_missing():
    db = _make_session()
    db.execute.return_value = _scalar_result([])

    result = await upsert_agent_session_summary(
        db,
        project_id="proj_1",
        agent_id="keeper:proj_1",
        session_id="sess_1",
        summary_text="- Fresh summary",
        message_count=4,
        refreshed_at=datetime(2026, 4, 1, 8, 25, 0),
    )

    assert result.session_id == "sess_1"
    assert result.summary_text == "- Fresh summary"
    db.add.assert_called_once_with(result)
    db.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_list_agent_runs_returns_rows():
    db = _make_session()
    row = MagicMock()
    row.id = "run_1"
    row.trace_id = "trace_1"
    row.project_id = "proj_1"
    row.agent_id = "keeper:proj_1"
    row.role = "keeper"
    row.invocation_source = "human"
    row.sender_name = "PM"
    row.status = "completed"
    row.llm_calls = 2
    row.tool_calls = 1
    row.total_input_tokens = 100
    row.total_output_tokens = 50
    row.duration_ms = 1200
    row.error_message = None
    row.started_at = datetime(2026, 4, 1, 8, 0, 0)
    row.finished_at = datetime(2026, 4, 1, 8, 0, 1)
    db.execute.return_value = _scalar_result([row])

    rows = await list_agent_runs(db, project_id="proj_1", limit=20)

    assert len(rows) == 1
    assert isinstance(rows[0], AgentRunWithUsage)
    assert rows[0].id == "run_1"
    assert rows[0].status == "completed"


@pytest.mark.asyncio
async def test_list_agent_runs_applies_offset():
    db = _make_session()
    row = MagicMock()
    row.id = "run_1"
    row.trace_id = "trace_1"
    row.project_id = "proj_1"
    row.agent_id = "keeper:proj_1"
    row.role = "keeper"
    row.invocation_source = "human"
    row.sender_name = "PM"
    row.status = "completed"
    row.llm_calls = 2
    row.tool_calls = 1
    row.total_input_tokens = 100
    row.total_output_tokens = 50
    row.duration_ms = 1200
    row.error_message = None
    row.started_at = datetime(2026, 4, 1, 8, 0, 0)
    row.finished_at = datetime(2026, 4, 1, 8, 0, 1)
    db.execute.return_value = _scalar_result([row])

    await list_agent_runs(db, project_id="proj_1", limit=20, offset=60)

    statement = db.execute.await_args.args[0]
    compiled = str(statement.compile(compile_kwargs={"literal_binds": True}))
    assert "OFFSET 60" in compiled


@pytest.mark.asyncio
async def test_get_agent_run_returns_one_row():
    db = _make_session()
    row = MagicMock()
    row.id = "run_1"
    row.trace_id = "trace_1"
    row.project_id = "proj_1"
    row.agent_id = "keeper:proj_1"
    row.role = "keeper"
    row.invocation_source = "human"
    row.sender_name = "PM"
    row.status = "completed"
    row.llm_calls = 2
    row.tool_calls = 1
    row.total_input_tokens = 100
    row.total_output_tokens = 50
    row.duration_ms = 1200
    row.error_message = None
    row.started_at = datetime(2026, 4, 1, 8, 0, 0)
    row.finished_at = datetime(2026, 4, 1, 8, 0, 1)
    db.execute.return_value = _scalar_result([row])

    run = await get_agent_run(db, project_id="proj_1", run_id="run_1")

    assert run is not None
    assert run.id == "run_1"


@pytest.mark.asyncio
async def test_list_agent_run_events_returns_ordered_rows():
    db = _make_session()
    event = MagicMock()
    event.sequence_no = 1
    event.event_type = "run_started"
    db.execute.return_value = _scalar_result([event])

    events = await list_agent_run_events(db, project_id="proj_1", run_id="run_1")

    assert len(events) == 1
    assert events[0].event_type == "run_started"


@pytest.mark.asyncio
async def test_list_tool_artifacts_filters_by_run_and_context():
    db = _make_session()
    row = _tool_artifact_row()
    db.execute.return_value = _scalar_result([row])

    artifacts = await list_tool_artifacts(
        db,
        project_id="proj_1",
        run_id="run_1",
        execution_context="skill",
        tool_use_id="call_1",
    )

    assert len(artifacts) == 1
    assert artifacts[0].id == "artifact_1"
    assert artifacts[0].execution_context == "skill"
    assert artifacts[0].execution_name == "intent-classifier"
    assert artifacts[0].full_content is None


@pytest.mark.asyncio
async def test_get_tool_artifact_returns_full_content():
    db = _make_session()
    row = _tool_artifact_row(full_content='{"rows": [1, 2, 3]}')
    db.execute.return_value = _scalar_result([row])

    artifact = await get_tool_artifact(
        db,
        project_id="proj_1",
        run_id="run_1",
        artifact_id="artifact_1",
    )

    assert artifact is not None
    assert artifact.id == "artifact_1"
    assert artifact.full_content == '{"rows": [1, 2, 3]}'


@pytest.mark.asyncio
async def test_list_effective_extension_assignments_returns_typed_rows():
    db = _make_session()
    row = _extension_assignment_row(agent_id="")
    db.execute.return_value = _scalar_result([row])

    assignments = await list_effective_extension_assignments(
        db,
        project_id="proj_1",
        agent_id="keeper:proj_1",
    )

    assert assignments == [
        ExtensionAssignmentRecord(
            project_id="proj_1",
            extension_id="bundle.prompt.eval",
            version="1.2.3",
            assignment_type="project",
            agent_id=None,
            enabled=True,
            assigned_by="admin",
            assigned_at=datetime(2026, 4, 1, 8, 13, 0),
        )
    ]


@pytest.mark.asyncio
async def test_list_effective_capability_bundle_assignments_returns_typed_rows():
    db = _make_session()
    row = _capability_bundle_assignment_row(agent_id="")
    db.execute.return_value = _scalar_result([row])

    assignments = await list_effective_capability_bundle_assignments(
        db,
        project_id="proj_1",
        agent_id="keeper:proj_1",
    )

    assert assignments == [
        CapabilityBundleAssignmentRecord(
            project_id="proj_1",
            bundle_id="bundle.prompt.eval",
            assignment_type="project",
            agent_id=None,
            assigned_by="admin",
            assigned_at=datetime(2026, 4, 1, 8, 14, 0),
        )
    ]


@pytest.mark.asyncio
async def test_list_agent_memory_entries_filters_by_runtime_provenance():
    db = _make_session()
    row = _memory_entry_row()
    db.execute.return_value = _scalar_result([row])

    entries = await list_agent_memory_entries(
        db,
        project_id="proj_1",
        agent_id="keeper:proj_1",
        session_id="sess_1",
        run_id="run_1",
    )

    assert len(entries) == 1
    assert entries[0].id == "mem_1"
    assert entries[0].source_event == "save_on_release"
    assert entries[0].content_text == "Customer prefers weekly summaries."


def test_get_session_policy_for_feishu_private():
    policy = get_session_policy("feishu_private")

    assert isinstance(policy, SessionPolicy)
    assert policy.max_messages == 120
    assert policy.inactivity_timeout == timedelta(hours=4)


def test_get_session_policy_for_feishu_group():
    policy = get_session_policy("feishu_group")

    assert policy.max_messages == 80
    assert policy.inactivity_timeout == timedelta(minutes=45)


def test_get_session_policy_for_telegram_group():
    policy = get_session_policy("telegram_group")

    assert policy.max_messages == 80
    assert policy.inactivity_timeout == timedelta(minutes=45)


def test_get_session_policy_for_web_direct():
    policy = get_session_policy("web_direct")

    assert policy.max_messages == 120
    assert policy.inactivity_timeout == timedelta(hours=4)


def test_get_session_policy_for_web_group():
    policy = get_session_policy("web_group")

    assert policy.max_messages == 80
    assert policy.inactivity_timeout == timedelta(minutes=45)
