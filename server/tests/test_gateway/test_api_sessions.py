"""Tests for projects API session endpoints."""

from __future__ import annotations

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from hive.db.queries import ConversationMessagePageRows
from hive.gateway.api.projects import (
    get_current_user,
    get_db_session,
    get_pool,
    get_workspace,
    router,
)


def _async_gen(session):
    async def _dep():
        yield session

    return _dep


def _scalar_result(rows: list[object]) -> MagicMock:
    result = MagicMock()
    result.scalars.return_value.all.return_value = rows
    result.scalars.return_value.first.return_value = rows[0] if rows else None
    return result


def _scalar_single(value: object) -> MagicMock:
    result = MagicMock()
    result.scalar.return_value = value
    return result


def _project(project_id: str = "proj1", pm_user_id: str = "pm_user"):
    p = MagicMock()
    p.id = project_id
    p.pm_user_id = pm_user_id
    p.name = "Project 1"
    p.status = "active"
    p.created_at = datetime(2026, 4, 1, 8, 0, 0)
    return p


def _session_row(**overrides):
    row = MagicMock()
    row.id = overrides.get("id", "sess_1")
    row.project_id = overrides.get("project_id", "proj1")
    row.agent_id = overrides.get("agent_id", "keeper:proj1")
    row.agent_role = overrides.get("agent_role", "keeper")
    row.source = overrides.get("source", "feishu_private")
    row.counterparty_id = overrides.get("counterparty_id", "pm_user")
    row.counterparty_name = overrides.get("counterparty_name", "PM")
    row.group_id = overrides.get("group_id")
    row.status = overrides.get("status", "active")
    row.message_count = overrides.get("message_count", 2)
    row.started_at = overrides.get("started_at", datetime(2026, 4, 1, 8, 0, 0))
    row.last_message_at = overrides.get("last_message_at", datetime(2026, 4, 1, 8, 5, 0))
    row.last_trace_id = overrides.get("last_trace_id", "trace_1")
    row.created_at = overrides.get("created_at", datetime(2026, 4, 1, 8, 0, 0))
    return row


def _message_row():
    row = MagicMock()
    row.id = "msg_1"
    row.session_id = "sess_1"
    row.project_id = "proj1"
    row.agent_id = "keeper:proj1"
    row.trace_id = "trace_1"
    row.role = "user"
    row.sender_id = "pm_user"
    row.sender_name = "PM"
    row.content_text = "hello"
    row.content_json = {}
    row.message_source_id = "om_1"
    row.created_at = datetime(2026, 4, 1, 8, 0, 0)
    return row


def _run_row():
    row = MagicMock()
    row.id = "run_1"
    row.trace_id = "trace_1"
    row.project_id = "proj1"
    row.agent_id = "keeper:proj1"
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
    return row


def _event_row():
    row = MagicMock()
    row.sequence_no = 1
    row.category = "run"
    row.event_type = "run_started"
    row.payload = {"sender": "PM"}
    row.created_at = datetime(2026, 4, 1, 8, 0, 0)
    return row


def _artifact_row():
    row = MagicMock()
    row.id = "artifact_1"
    row.run_id = "run_1"
    row.trace_id = "trace_1"
    row.project_id = "proj1"
    row.agent_id = "keeper:proj1"
    row.tool_use_id = "call_1"
    row.tool_name = "run_skill"
    row.execution_context = "skill"
    row.execution_name = "intent-classifier"
    row.artifact_class = "text_blob"
    row.summary_text = "[Tool output compacted]\n[Full output persisted as artifact artifact_1.]"
    row.raw_size_chars = 2200
    row.content_sha256 = "abc123"
    row.metadata = {"summary_chars": 120}
    row.full_content = '{"result": "ok"}'
    row.created_at = datetime(2026, 4, 1, 8, 0, 2)
    return row


def _client(session: AsyncMock, current_user: dict, pool: object | None = None) -> TestClient:
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: current_user
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_pool] = lambda: pool or MagicMock()
    app.dependency_overrides[get_workspace] = lambda: MagicMock()
    return TestClient(app)


def test_list_project_sessions_returns_session_rows():
    db = AsyncMock()
    db.execute.return_value = _scalar_result([_project()])
    web_session = _session_row(source="web")

    with patch("hive.gateway.api.projects.list_conversation_sessions", AsyncMock(return_value=[web_session])):
        client = _client(db, {"user_id": "pm_user", "role": "pm"})
        resp = client.get("/api/projects/proj1/sessions")

    assert resp.status_code == 200
    body = resp.json()
    assert len(body) == 1
    assert body[0]["session_id"] == "sess_1"
    assert body[0]["agent_id"] == "keeper:proj1"
    assert body[0]["source"] == "web_direct"


def test_list_project_sessions_forwards_offset():
    db = AsyncMock()
    db.execute.return_value = _scalar_result([_project()])
    list_sessions = AsyncMock(return_value=[_session_row(source="web")])

    with patch("hive.gateway.api.projects.list_conversation_sessions", list_sessions):
        client = _client(db, {"user_id": "pm_user", "role": "pm"})
        resp = client.get("/api/projects/proj1/sessions?limit=100&offset=100")

    assert resp.status_code == 200
    assert list_sessions.await_args.kwargs["limit"] == 100
    assert list_sessions.await_args.kwargs["offset"] == 100


def test_get_project_session_detail_returns_messages():
    db = AsyncMock()
    db.execute.return_value = _scalar_result([_project()])
    web_session = _session_row(source="web")

    with (
        patch("hive.gateway.api.projects.get_conversation_session", AsyncMock(return_value=web_session)),
        patch("hive.gateway.api.projects.list_conversation_messages", AsyncMock(return_value=[_message_row()])),
        patch("hive.gateway.api.projects.map_run_ids_for_trace_ids", AsyncMock(return_value={"trace_1": "run_1"})),
    ):
        client = _client(db, {"user_id": "pm_user", "role": "pm"})
        resp = client.get("/api/projects/proj1/sessions/sess_1")

    assert resp.status_code == 200
    body = resp.json()
    assert body["session_id"] == "sess_1"
    assert body["source"] == "web_direct"
    assert len(body["messages"]) == 1
    assert body["messages"][0]["message_id"] == "msg_1"
    assert body["messages"][0]["content_text"] == "hello"
    assert body["messages"][0]["run_id"] == "run_1"


def test_get_project_session_messages_returns_paginated_slice():
    db = AsyncMock()
    db.execute.return_value = _scalar_result([_project()])
    web_session = _session_row(source="web")

    with (
        patch("hive.gateway.api.projects.get_conversation_session", AsyncMock(return_value=web_session)),
        patch(
            "hive.gateway.api.projects.list_conversation_message_page",
            AsyncMock(
                return_value=ConversationMessagePageRows(
                    messages=[_message_row()],
                    has_more_before=True,
                )
            ),
        ),
        patch("hive.gateway.api.projects.map_run_ids_for_trace_ids", AsyncMock(return_value={"trace_1": "run_1"})),
    ):
        client = _client(db, {"user_id": "pm_user", "role": "pm"})
        resp = client.get("/api/projects/proj1/sessions/sess_1/messages?limit=25")

    assert resp.status_code == 200
    body = resp.json()
    assert body["session_id"] == "sess_1"
    assert body["has_more_before"] is True
    assert len(body["messages"]) == 1
    assert body["messages"][0]["run_id"] == "run_1"


def test_get_project_session_messages_404_when_before_cursor_is_missing():
    db = AsyncMock()
    db.execute.return_value = _scalar_result([_project()])
    web_session = _session_row(source="web")

    with (
        patch("hive.gateway.api.projects.get_conversation_session", AsyncMock(return_value=web_session)),
        patch("hive.gateway.api.projects.get_conversation_message", AsyncMock(return_value=None)),
    ):
        client = _client(db, {"user_id": "pm_user", "role": "pm"})
        resp = client.get("/api/projects/proj1/sessions/sess_1/messages?before_message_id=missing")

    assert resp.status_code == 404
    assert resp.json()["detail"] == "Message not found"


def test_get_project_session_detail_404_when_missing():
    db = AsyncMock()
    db.execute.return_value = _scalar_result([_project()])

    with patch("hive.gateway.api.projects.get_conversation_session", AsyncMock(return_value=None)):
        client = _client(db, {"user_id": "pm_user", "role": "pm"})
        resp = client.get("/api/projects/proj1/sessions/missing")

    assert resp.status_code == 404


def test_create_keeper_web_session_returns_transcript_detail():
    db = AsyncMock()
    db.execute.return_value = _scalar_result([_project(pm_user_id="pm_user")])
    pool = MagicMock()
    keeper = MagicMock()

    async def _run_after_commit(text: str, *, sender: str, session_id: str) -> str:
        assert db.commit.await_count == 1
        return "keeper reply"

    keeper.run = AsyncMock(side_effect=_run_after_commit)
    pool.get_or_create = AsyncMock(return_value=keeper)
    pool.release = AsyncMock()

    web_session = _session_row()
    web_session.source = "web"
    web_session.counterparty_id = "pm_user"
    web_session.counterparty_name = "pm_user"
    web_session.message_count = 2

    assistant_message = _message_row()
    assistant_message.id = "msg_2"
    assistant_message.role = "assistant"
    assistant_message.sender_id = None
    assistant_message.sender_name = "Keeper"
    assistant_message.content_text = "keeper reply"
    assistant_message.message_source_id = None

    choose_session = AsyncMock(return_value=web_session)

    with (
        patch("hive.gateway.api.projects.load_project_config", return_value={}),
        patch("hive.gateway.api.projects.build_keeper_config", return_value=MagicMock(agent_id="keeper:proj1")),
        patch("hive.gateway.api.projects.choose_conversation_session", choose_session),
        patch("hive.gateway.api.projects.append_conversation_message", AsyncMock()),
        patch("hive.gateway.api.projects.bind_trace_llm_usage_to_session", AsyncMock()),
        patch(
            "hive.gateway.api.projects.list_conversation_messages",
            AsyncMock(return_value=[_message_row(), assistant_message]),
        ),
        patch("hive.gateway.api.projects.map_run_ids_for_trace_ids", AsyncMock(return_value={})),
    ):
        client = _client(db, {"user_id": "pm_user", "role": "pm"}, pool=pool)
        resp = client.post(
            "/api/projects/proj1/keeper-sessions",
            json={"content_text": "Need an update"},
        )

    assert resp.status_code == 201
    body = resp.json()
    assert body["source"] == "web_direct"
    assert body["session_id"] == "sess_1"
    assert body["messages"][-1]["content_text"] == "keeper reply"
    assert choose_session.await_args.kwargs["source"] == "web_direct"
    assert db.commit.await_count == 2
    pool.get_or_create.assert_awaited_once()
    pool.release.assert_awaited_once_with("keeper:proj1")
    keeper.run.assert_awaited_once_with("Need an update", sender="pm_user", session_id="sess_1")


def test_post_project_session_message_appends_to_existing_web_session():
    db = AsyncMock()
    db.execute.return_value = _scalar_result([_project(pm_user_id="pm_user")])
    pool = MagicMock()
    keeper = MagicMock()
    keeper.run = AsyncMock(return_value="follow-up reply")
    pool.get_or_create = AsyncMock(return_value=keeper)
    pool.release = AsyncMock()

    web_session = _session_row()
    web_session.source = "web"

    assistant_message = _message_row()
    assistant_message.id = "msg_2"
    assistant_message.role = "assistant"
    assistant_message.sender_id = None
    assistant_message.sender_name = "Keeper"
    assistant_message.content_text = "follow-up reply"
    assistant_message.message_source_id = None

    with (
        patch("hive.gateway.api.projects.get_conversation_session", AsyncMock(return_value=web_session)),
        patch("hive.gateway.api.projects.load_project_config", return_value={}),
        patch("hive.gateway.api.projects.build_keeper_config", return_value=MagicMock(agent_id="keeper:proj1")),
        patch("hive.gateway.api.projects.append_conversation_message", AsyncMock()),
        patch(
            "hive.gateway.api.projects.list_conversation_messages",
            AsyncMock(return_value=[_message_row(), assistant_message]),
        ),
        patch("hive.gateway.api.projects.map_run_ids_for_trace_ids", AsyncMock(return_value={})),
    ):
        client = _client(db, {"user_id": "pm_user", "role": "pm"}, pool=pool)
        resp = client.post(
            "/api/projects/proj1/sessions/sess_1/messages",
            json={"content_text": "Please continue"},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["session_id"] == "sess_1"
    assert body["messages"][-1]["content_text"] == "follow-up reply"
    pool.release.assert_awaited_once_with("keeper:proj1")
    keeper.run.assert_awaited_once_with("Please continue", sender="pm_user", session_id="sess_1")


def test_post_project_session_message_accepts_web_direct_session():
    db = AsyncMock()
    db.execute.return_value = _scalar_result([_project(pm_user_id="pm_user")])
    pool = MagicMock()
    keeper = MagicMock()
    keeper.run = AsyncMock(return_value="follow-up reply")
    pool.get_or_create = AsyncMock(return_value=keeper)

    web_session = _session_row()
    web_session.source = "web_direct"

    assistant_message = _message_row()
    assistant_message.id = "msg_2"
    assistant_message.role = "assistant"
    assistant_message.sender_id = None
    assistant_message.sender_name = "Keeper"
    assistant_message.content_text = "follow-up reply"
    assistant_message.message_source_id = None

    with (
        patch("hive.gateway.api.projects.get_conversation_session", AsyncMock(return_value=web_session)),
        patch("hive.gateway.api.projects.load_project_config", return_value={}),
        patch("hive.gateway.api.projects.build_keeper_config", return_value=MagicMock(agent_id="keeper:proj1")),
        patch("hive.gateway.api.projects.append_conversation_message", AsyncMock()),
        patch(
            "hive.gateway.api.projects.list_conversation_messages",
            AsyncMock(return_value=[_message_row(), assistant_message]),
        ),
        patch("hive.gateway.api.projects.map_run_ids_for_trace_ids", AsyncMock(return_value={})),
    ):
        client = _client(db, {"user_id": "pm_user", "role": "pm"}, pool=pool)
        resp = client.post(
            "/api/projects/proj1/sessions/sess_1/messages",
            json={"content_text": "Please continue"},
        )

    assert resp.status_code == 200
    assert resp.json()["source"] == "web_direct"
    keeper.run.assert_awaited_once_with("Please continue", sender="pm_user", session_id="sess_1")


def test_post_project_session_message_rejects_non_web_session():
    db = AsyncMock()
    db.execute.return_value = _scalar_result([_project(pm_user_id="pm_user")])

    dm_session = _session_row()
    dm_session.source = "feishu_private"

    with patch("hive.gateway.api.projects.get_conversation_session", AsyncMock(return_value=dm_session)):
        client = _client(db, {"user_id": "pm_user", "role": "pm"})
        resp = client.post(
            "/api/projects/proj1/sessions/sess_1/messages",
            json={"content_text": "Please continue"},
        )

    assert resp.status_code == 400
    assert resp.json()["detail"] == "Only web direct sessions can be continued from the dashboard"


def test_list_project_runs_returns_rows():
    db = AsyncMock()
    db.execute.side_effect = [_scalar_result([_project()]), _scalar_single(1)]

    with patch("hive.gateway.api.projects.list_agent_runs", AsyncMock(return_value=[_run_row()])):
        client = _client(db, {"user_id": "pm_user", "role": "pm"})
        resp = client.get("/api/projects/proj1/runs")

    assert resp.status_code == 200
    body = resp.json()
    assert body["total_count"] == 1
    assert body["items"][0]["run_id"] == "run_1"
    assert body["items"][0]["agent_id"] == "keeper:proj1"


def test_list_project_runs_forwards_offset():
    db = AsyncMock()
    db.execute.side_effect = [_scalar_result([_project()]), _scalar_single(35)]
    list_runs = AsyncMock(return_value=[_run_row()])

    with patch("hive.gateway.api.projects.list_agent_runs", list_runs):
        client = _client(db, {"user_id": "pm_user", "role": "pm"})
        resp = client.get("/api/projects/proj1/runs?limit=100&offset=200")

    assert resp.status_code == 200
    assert resp.json()["total_count"] == 35
    assert list_runs.await_args.kwargs["limit"] == 100
    assert list_runs.await_args.kwargs["offset"] == 200


def test_get_project_run_detail_returns_events_and_spans():
    db = AsyncMock()
    db.execute.return_value = _scalar_result([_project()])
    span = MagicMock()
    span.span_id = "span_1"
    span.parent_span_id = None
    span.operation = "agent.run"
    span.status = "ok"
    span.start_time = datetime(2026, 4, 1, 8, 0, 0)
    span.duration_ms = 100
    span.attributes = {"foo": "bar"}

    with (
        patch("hive.gateway.api.projects.get_agent_run", AsyncMock(return_value=_run_row())),
        patch("hive.gateway.api.projects.list_agent_run_events", AsyncMock(return_value=[_event_row()])),
        patch("hive.gateway.api.projects.get_trace_spans", AsyncMock(return_value=[span])),
    ):
        client = _client(db, {"user_id": "pm_user", "role": "pm"})
        resp = client.get("/api/projects/proj1/runs/run_1")

    assert resp.status_code == 200
    body = resp.json()
    assert body["run_id"] == "run_1"
    assert body["events"][0]["event_type"] == "run_started"
    assert body["spans"][0]["span_id"] == "span_1"


def test_get_project_run_detail_allows_nested_event_payloads():
    db = AsyncMock()
    db.execute.return_value = _scalar_result([_project()])
    nested_event = _event_row()
    nested_event.event_type = "llm_call_completed"
    nested_event.payload = {
        "usage": {"input_tokens": 100, "output_tokens": 50},
        "tool_names": ["send_message"],
        "has_tool_calls": True,
    }

    with (
        patch("hive.gateway.api.projects.get_agent_run", AsyncMock(return_value=_run_row())),
        patch("hive.gateway.api.projects.list_agent_run_events", AsyncMock(return_value=[nested_event])),
        patch("hive.gateway.api.projects.get_trace_spans", AsyncMock(return_value=[])),
    ):
        client = _client(db, {"user_id": "pm_user", "role": "pm"})
        resp = client.get("/api/projects/proj1/runs/run_1")

    assert resp.status_code == 200
    body = resp.json()
    assert body["events"][0]["payload"]["usage"]["input_tokens"] == 100
    assert body["events"][0]["payload"]["tool_names"] == ["send_message"]


def test_list_project_run_artifacts_returns_filtered_rows():
    db = AsyncMock()
    db.execute.return_value = _scalar_result([_project()])

    with (
        patch("hive.gateway.api.projects.get_agent_run", AsyncMock(return_value=_run_row())),
        patch(
            "hive.gateway.api.projects.list_tool_artifacts",
            AsyncMock(return_value=[_artifact_row()]),
        ) as list_artifacts,
    ):
        client = _client(db, {"user_id": "pm_user", "role": "pm"})
        resp = client.get(
            "/api/projects/proj1/runs/run_1/artifacts",
            params={"execution_context": "skill", "tool_use_id": "call_1"},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body[0]["artifact_id"] == "artifact_1"
    assert body[0]["execution_context"] == "skill"
    assert body[0]["execution_name"] == "intent-classifier"
    list_artifacts.assert_awaited_once_with(
        db,
        project_id="proj1",
        run_id="run_1",
        execution_context="skill",
        tool_use_id="call_1",
    )


def test_get_project_run_artifact_returns_full_content():
    db = AsyncMock()
    db.execute.return_value = _scalar_result([_project()])

    with (
        patch("hive.gateway.api.projects.get_agent_run", AsyncMock(return_value=_run_row())),
        patch("hive.gateway.api.projects.get_tool_artifact", AsyncMock(return_value=_artifact_row())),
    ):
        client = _client(db, {"user_id": "pm_user", "role": "pm"})
        resp = client.get("/api/projects/proj1/runs/run_1/artifacts/artifact_1")

    assert resp.status_code == 200
    body = resp.json()
    assert body["artifact_id"] == "artifact_1"
    assert body["full_content"] == '{"result": "ok"}'
