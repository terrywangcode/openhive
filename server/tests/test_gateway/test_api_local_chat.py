"""Tests for Local Chat Scout room API endpoints."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import yaml
from fastapi import FastAPI
from fastapi.testclient import TestClient

from hive.agent.scope import AgentScope
from hive.agent.tools.scout_tools import SendMessageTool
from hive.gateway.api.projects import get_current_user, get_db_session, get_pool, get_workspace, router


def _async_gen(session):
    async def _dep():
        yield session

    return _dep


def _project(project_id: str = "proj1", pm_user_id: str = "pm_user"):
    project = MagicMock()
    project.id = project_id
    project.pm_user_id = pm_user_id
    project.name = "Project 1"
    project.status = "active"
    project.created_at = datetime(2026, 4, 1, 8, 0, 0)
    return project


def _local_room():
    room = MagicMock()
    room.id = "room_1"
    room.project_id = "proj1"
    room.chat_id = "webgrp:room_1"
    room.name = "Ops Room"
    room.created_at = datetime(2026, 4, 1, 8, 0, 0)
    return room


def _conversation():
    conversation = MagicMock()
    conversation.id = "sess_room_1"
    conversation.project_id = "proj1"
    return conversation


def _scalar_result(rows: list[object]) -> MagicMock:
    result = MagicMock()
    result.scalars.return_value.all.return_value = rows
    return result


def _client(
    session: AsyncMock,
    current_user: dict,
    *,
    pool: object | None = None,
    workspace: Path | None = None,
) -> TestClient:
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: current_user
    app.dependency_overrides[get_db_session] = _async_gen(session)
    app.dependency_overrides[get_pool] = lambda: pool or MagicMock()
    app.dependency_overrides[get_workspace] = lambda: workspace or Path("/tmp")
    return TestClient(app)


def test_create_local_chat_room_writes_group_agent_and_files(tmp_path: Path):
    db = AsyncMock()
    db.add = MagicMock()
    db.commit = AsyncMock()

    room_detail = {
        "room_id": "room_1",
        "project_id": "proj1",
        "room_name": "Ops Room",
        "scout_agent_id": "scout:proj1:room_1",
        "source": "web_group",
        "transcript_session_id": None,
        "message_count": 0,
        "last_trace_id": None,
        "last_message_at": None,
        "created_at": "2026-04-01T08:00:00",
        "messages": [],
    }

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch("hive.gateway.api.projects._build_local_chat_room_detail", AsyncMock(return_value=room_detail)),
    ):
        client = _client(db, {"user_id": "pm_user", "role": "pm"}, workspace=tmp_path)
        resp = client.post(
            "/api/projects/proj1/local-chat/rooms",
            json={"room_name": "Ops Room"},
        )

    assert resp.status_code == 201
    added_rows = [call.args[0] for call in db.add.call_args_list]
    room_row = added_rows[0]
    agent_row = added_rows[1]
    assert room_row.im_platform == "web_local"
    assert room_row.channel_id is None
    assert room_row.chat_id.startswith("webgrp:")
    assert room_row.name == "Ops Room"
    assert agent_row.group_id == room_row.chat_id
    assert agent_row.id == f"scout:proj1:{room_row.id}"
    config_path = tmp_path / "proj1" / "groups" / room_row.chat_id / "config.yaml"
    assert config_path.exists()
    assert (tmp_path / "proj1" / "groups" / room_row.chat_id / "MEMORY.md").exists()
    saved_config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert saved_config["scout"]["role"] == "You are a collaborative Scout helping the Local Chat room participants."
    assert "llm" not in saved_config["scout"]


def test_list_local_chat_rooms_returns_summaries():
    db = AsyncMock()
    room = _local_room()
    db.execute.return_value = _scalar_result([room])
    room_summary = {
        "room_id": room.id,
        "project_id": room.project_id,
        "room_name": room.name,
        "scout_agent_id": "scout:proj1:room_1",
        "source": "web_group",
        "transcript_session_id": None,
        "message_count": 0,
        "last_trace_id": None,
        "last_message_at": None,
        "created_at": "2026-04-01T08:00:00",
    }

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch("hive.gateway.api.projects._build_local_chat_room_summary", AsyncMock(return_value=room_summary)),
    ):
        client = _client(db, {"user_id": "pm_user", "role": "pm"})
        resp = client.get("/api/projects/proj1/local-chat/rooms")

    assert resp.status_code == 200
    assert resp.json()[0]["room_id"] == "room_1"
    assert resp.json()[0]["source"] == "web_group"


def test_post_local_chat_room_message_routes_through_web_group_and_persists_reply():
    db = AsyncMock()
    db.add = MagicMock()
    db.commit = AsyncMock()
    room = _local_room()
    conversation = _conversation()
    pool = MagicMock()
    scout = MagicMock()
    scout.tools = None

    async def _run_after_commit(text: str, *, sender: str, session_id: str) -> str:
        assert db.commit.await_count == 1
        return "Scout reply"

    scout.run = AsyncMock(side_effect=_run_after_commit)
    pool.get_or_create = AsyncMock(return_value=scout)
    pool.release = AsyncMock()
    choose_session = AsyncMock(return_value=conversation)
    append_message = AsyncMock()
    bind_trace = AsyncMock()
    room_detail = {
        "room_id": room.id,
        "project_id": room.project_id,
        "room_name": room.name,
        "scout_agent_id": "scout:proj1:room_1",
        "source": "web_group",
        "transcript_session_id": conversation.id,
        "message_count": 2,
        "last_trace_id": "trace_1",
        "last_message_at": "2026-04-01T08:05:00",
        "created_at": "2026-04-01T08:00:00",
        "messages": [],
    }

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch("hive.gateway.api.projects._get_local_chat_room", AsyncMock(return_value=room)),
        patch("hive.gateway.api.projects.load_project_config", return_value={}),
        patch("hive.gateway.api.projects.load_group_config", return_value={}),
        patch("hive.gateway.api.projects.build_scout_config", return_value=MagicMock(agent_id="scout:proj1:room_1")),
        patch("hive.gateway.api.projects.choose_conversation_session", choose_session),
        patch("hive.gateway.api.projects.append_conversation_message", append_message),
        patch("hive.gateway.api.projects.bind_trace_llm_usage_to_session", bind_trace),
        patch("hive.gateway.api.projects._build_local_chat_room_detail", AsyncMock(return_value=room_detail)),
    ):
        client = _client(db, {"user_id": "pm_user", "role": "pm"}, pool=pool)
        resp = client.post(
            "/api/projects/proj1/local-chat/rooms/room_1/messages",
            json={"sender_id": "alice", "sender_name": "Alice", "content_text": "What changed today?"},
        )

    assert resp.status_code == 200
    assert choose_session.await_args.kwargs["source"] == "web_group"
    assert append_message.await_args_list[0].kwargs["role"] == "user"
    assert append_message.await_args_list[0].kwargs["sender_id"] == "alice"
    assert append_message.await_args_list[0].kwargs["sender_name"] == "Alice"
    assert append_message.await_args_list[1].kwargs["role"] == "assistant"
    assert append_message.await_args_list[1].kwargs["content_text"] == "Scout reply"
    assert db.commit.await_count == 2
    bind_trace.assert_awaited_once()
    scout.run.assert_awaited_once_with("What changed today?", sender="Alice", session_id="sess_room_1")
    pool.release.assert_awaited_once_with("scout:proj1:room_1")


def test_post_local_chat_room_message_persists_send_message_tool_output_without_fallback():
    db = AsyncMock()
    db.add = MagicMock()
    db.commit = AsyncMock()
    room = _local_room()
    conversation = _conversation()
    pool = MagicMock()
    send_tool = SendMessageTool(
        scope=AgentScope(
            project_id="proj1",
            group_id=room.chat_id,
            agent_id="scout:proj1:room_1",
        )
    )
    tools = MagicMock()
    tools._tools = {"send_message": send_tool}
    scout = MagicMock()
    scout.tools = tools

    async def _run_with_tool(text: str, *, sender: str, session_id: str):
        assert db.commit.await_count == 1
        await send_tool.execute(text="Tool follow-up for the room")
        return ""

    scout.run = AsyncMock(side_effect=_run_with_tool)
    pool.get_or_create = AsyncMock(return_value=scout)
    pool.release = AsyncMock()
    append_message = AsyncMock()
    room_detail = {
        "room_id": room.id,
        "project_id": room.project_id,
        "room_name": room.name,
        "scout_agent_id": "scout:proj1:room_1",
        "source": "web_group",
        "transcript_session_id": conversation.id,
        "message_count": 2,
        "last_trace_id": "trace_1",
        "last_message_at": "2026-04-01T08:05:00",
        "created_at": "2026-04-01T08:00:00",
        "messages": [],
    }

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch("hive.gateway.api.projects._get_local_chat_room", AsyncMock(return_value=room)),
        patch("hive.gateway.api.projects.load_project_config", return_value={}),
        patch("hive.gateway.api.projects.load_group_config", return_value={}),
        patch("hive.gateway.api.projects.build_scout_config", return_value=MagicMock(agent_id="scout:proj1:room_1")),
        patch("hive.gateway.api.projects.choose_conversation_session", AsyncMock(return_value=conversation)),
        patch("hive.gateway.api.projects.append_conversation_message", append_message),
        patch("hive.gateway.api.projects.bind_trace_llm_usage_to_session", AsyncMock()),
        patch("hive.gateway.api.projects._build_local_chat_room_detail", AsyncMock(return_value=room_detail)),
    ):
        client = _client(db, {"user_id": "pm_user", "role": "pm"}, pool=pool)
        resp = client.post(
            "/api/projects/proj1/local-chat/rooms/room_1/messages",
            json={"sender_id": "bob", "sender_name": "Bob", "content_text": "Please notify the room."},
        )

    assert resp.status_code == 200
    assert len(append_message.await_args_list) == 2
    assert append_message.await_args_list[0].kwargs["role"] == "user"
    assert append_message.await_args_list[1].kwargs["role"] == "assistant"
    assert append_message.await_args_list[1].kwargs["content_text"] == "Tool follow-up for the room"
    assert db.commit.await_count == 2
    pool.release.assert_awaited_once_with("scout:proj1:room_1")


def test_release_project_runtime_agents_releases_project_owned_pool_entries():
    db = AsyncMock()
    pool = MagicMock()
    pool.list_agents = AsyncMock(
        side_effect=[
            [
                {"agent_id": "keeper:proj1", "role": "keeper"},
                {"agent_id": "scout:proj1:room_1", "role": "scout"},
                {"agent_id": "worker:proj1:writer:abcd1234", "role": "worker"},
                {"agent_id": "keeper:proj2", "role": "keeper"},
                {"agent_id": "queen", "role": "queen"},
            ],
            [
                {"agent_id": "keeper:proj2", "role": "keeper"},
                {"agent_id": "queen", "role": "queen"},
            ],
        ]
    )
    pool.release = AsyncMock()

    with patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())):
        client = _client(db, {"user_id": "pm_user", "role": "pm"}, pool=pool)
        resp = client.post("/api/projects/proj1/runtime/release-active-agents")

    assert resp.status_code == 200
    assert resp.json() == {
        "released_count": 3,
        "released_agent_ids": [
            "keeper:proj1",
            "scout:proj1:room_1",
            "worker:proj1:writer:abcd1234",
        ],
        "remaining_active_count": 0,
        "remaining_active_agent_ids": [],
    }
    assert [call.args[0] for call in pool.release.await_args_list] == [
        "keeper:proj1",
        "scout:proj1:room_1",
        "worker:proj1:writer:abcd1234",
    ]


def test_post_local_chat_room_message_returns_room_detail_when_scout_setup_fails():
    db = AsyncMock()
    db.add = MagicMock()
    db.commit = AsyncMock()
    room = _local_room()
    conversation = _conversation()
    pool = MagicMock()
    pool.get_or_create = AsyncMock(side_effect=RuntimeError("missing Scout credentials"))
    append_message = AsyncMock()
    room_detail = {
        "room_id": room.id,
        "project_id": room.project_id,
        "room_name": room.name,
        "scout_agent_id": "scout:proj1:room_1",
        "source": "web_group",
        "transcript_session_id": conversation.id,
        "message_count": 2,
        "last_trace_id": "trace_1",
        "last_message_at": "2026-04-01T08:05:00",
        "created_at": "2026-04-01T08:00:00",
        "messages": [],
    }

    with (
        patch("hive.gateway.api.projects._get_project_for_user", AsyncMock(return_value=_project())),
        patch("hive.gateway.api.projects._get_local_chat_room", AsyncMock(return_value=room)),
        patch("hive.gateway.api.projects.load_project_config", return_value={}),
        patch("hive.gateway.api.projects.load_group_config", return_value={}),
        patch("hive.gateway.api.projects.resolve_scout_ai_settings", AsyncMock(return_value=MagicMock())),
        patch("hive.gateway.api.projects.llm_config_from_effective_settings", return_value=MagicMock()),
        patch("hive.gateway.api.projects.build_scout_config", return_value=MagicMock(agent_id="scout:proj1:room_1")),
        patch("hive.gateway.api.projects.choose_conversation_session", AsyncMock(return_value=conversation)),
        patch("hive.gateway.api.projects.append_conversation_message", append_message),
        patch("hive.gateway.api.projects._build_local_chat_room_detail", AsyncMock(return_value=room_detail)),
    ):
        client = _client(db, {"user_id": "pm_user", "role": "pm"}, pool=pool)
        resp = client.post(
            "/api/projects/proj1/local-chat/rooms/room_1/messages",
            json={"sender_id": "alice", "sender_name": "Alice", "content_text": "What changed today?"},
        )

    assert resp.status_code == 200
    assert len(append_message.await_args_list) == 2
    assert append_message.await_args_list[0].kwargs["role"] == "user"
    assert append_message.await_args_list[1].kwargs["role"] == "assistant"
    assert (
        append_message.await_args_list[1].kwargs["content_text"]
        == "An error occurred while preparing this Local Chat room message. Please try again later."
    )
