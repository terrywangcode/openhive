"""Tests for projects API session endpoints."""

from __future__ import annotations

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from hive.gateway.api.projects import get_current_user, get_db_session, get_pool, get_workspace, router


def _async_gen(session):
    async def _dep():
        yield session

    return _dep


def _scalar_result(rows: list[object]) -> MagicMock:
    result = MagicMock()
    result.scalars.return_value.all.return_value = rows
    result.scalars.return_value.first.return_value = rows[0] if rows else None
    return result


def _project(project_id: str = "proj1", pm_user_id: str = "pm_user"):
    p = MagicMock()
    p.id = project_id
    p.pm_user_id = pm_user_id
    p.name = "Project 1"
    p.status = "active"
    p.created_at = datetime(2026, 4, 1, 8, 0, 0)
    return p


def _session_row():
    row = MagicMock()
    row.id = "sess_1"
    row.project_id = "proj1"
    row.agent_id = "keeper:proj1"
    row.agent_role = "keeper"
    row.source = "feishu_private"
    row.counterparty_id = "pm_user"
    row.counterparty_name = "PM"
    row.group_id = None
    row.status = "active"
    row.message_count = 2
    row.started_at = datetime(2026, 4, 1, 8, 0, 0)
    row.last_message_at = datetime(2026, 4, 1, 8, 5, 0)
    row.last_trace_id = "trace_1"
    row.created_at = datetime(2026, 4, 1, 8, 0, 0)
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

    with patch("hive.gateway.api.projects.list_conversation_sessions", AsyncMock(return_value=[_session_row()])):
        client = _client(db, {"user_id": "pm_user", "role": "pm"})
        resp = client.get("/api/projects/proj1/sessions")

    assert resp.status_code == 200
    body = resp.json()
    assert len(body) == 1
    assert body[0]["session_id"] == "sess_1"
    assert body[0]["agent_id"] == "keeper:proj1"


def test_get_project_session_detail_returns_messages():
    db = AsyncMock()
    db.execute.return_value = _scalar_result([_project()])

    with (
        patch("hive.gateway.api.projects.get_conversation_session", AsyncMock(return_value=_session_row())),
        patch("hive.gateway.api.projects.list_conversation_messages", AsyncMock(return_value=[_message_row()])),
    ):
        client = _client(db, {"user_id": "pm_user", "role": "pm"})
        resp = client.get("/api/projects/proj1/sessions/sess_1")

    assert resp.status_code == 200
    body = resp.json()
    assert body["session_id"] == "sess_1"
    assert len(body["messages"]) == 1
    assert body["messages"][0]["message_id"] == "msg_1"
    assert body["messages"][0]["content_text"] == "hello"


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
    keeper.run = AsyncMock(return_value="keeper reply")
    pool.get_or_create = AsyncMock(return_value=keeper)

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

    with (
        patch("hive.gateway.api.projects.load_project_config", return_value={}),
        patch("hive.gateway.api.projects.build_keeper_config", return_value=MagicMock(agent_id="keeper:proj1")),
        patch("hive.gateway.api.projects.choose_conversation_session", AsyncMock(return_value=web_session)),
        patch("hive.gateway.api.projects.append_conversation_message", AsyncMock()),
        patch(
            "hive.gateway.api.projects.list_conversation_messages",
            AsyncMock(return_value=[_message_row(), assistant_message]),
        ),
    ):
        client = _client(db, {"user_id": "pm_user", "role": "pm"}, pool=pool)
        resp = client.post(
            "/api/projects/proj1/keeper-sessions",
            json={"content_text": "Need an update"},
        )

    assert resp.status_code == 201
    body = resp.json()
    assert body["source"] == "web"
    assert body["session_id"] == "sess_1"
    assert body["messages"][-1]["content_text"] == "keeper reply"
    pool.get_or_create.assert_awaited_once()
    keeper.run.assert_awaited_once_with("Need an update", sender="pm_user")


def test_post_project_session_message_appends_to_existing_web_session():
    db = AsyncMock()
    db.execute.return_value = _scalar_result([_project(pm_user_id="pm_user")])
    pool = MagicMock()
    keeper = MagicMock()
    keeper.run = AsyncMock(return_value="follow-up reply")
    pool.get_or_create = AsyncMock(return_value=keeper)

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
    keeper.run.assert_awaited_once_with("Please continue", sender="pm_user")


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
    assert resp.json()["detail"] == "Only web sessions can be continued from the dashboard"
