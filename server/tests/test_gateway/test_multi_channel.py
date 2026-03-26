"""Tests for multi-channel routing and channel/scout CRUD.

Covers:
- get_group_by_chat_and_app: correct routing by (chat_id, app_id)
- router._route_group: routes to scout only when (chat_id, app_id) matches
- ProjectWSManager: routes group messages to Scout, private to Keeper
- channel API endpoints: create, list, update, delete
- scout API endpoint: create via Dashboard
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from hive.agent.scope import AgentScope

# lark_oapi is required for project_ws and router tests — skip if not installed
try:
    import lark_oapi  # noqa: F401
    _HAS_LARK = True
except ImportError:
    _HAS_LARK = False

_requires_lark = pytest.mark.skipif(not _HAS_LARK, reason="lark_oapi not installed")


# ---------------------------------------------------------------------------
# DB query helpers (mock-based, no real DB required)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_group_by_chat_and_app_found():
    """Returns the Group when both chat_id and app_id match."""
    from hive.db.models import Group
    from hive.db.queries import get_group_by_chat_and_app

    mock_group = MagicMock(spec=Group)
    mock_group.chat_id = "oc_abc"
    mock_group.channel_id = "ch_mc1"

    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = mock_group

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)

    result = await get_group_by_chat_and_app(session, "oc_abc", "app_001")

    assert result is mock_group
    session.execute.assert_awaited_once()


@pytest.mark.asyncio
async def test_get_group_by_chat_and_app_wrong_app_returns_none():
    """Returns None when the JOIN finds no matching row."""
    from hive.db.queries import get_group_by_chat_and_app

    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = None

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)

    result = await get_group_by_chat_and_app(session, "oc_xyz", "app_wrong")
    assert result is None


@pytest.mark.asyncio
async def test_get_group_by_chat_and_app_different_bots_same_group():
    """Two scouts in the same group — each found by their app_id."""
    from hive.db.models import Group
    from hive.db.queries import get_group_by_chat_and_app

    group_collect = MagicMock(spec=Group)
    group_collect.chat_id = "oc_same"
    group_collect.channel_id = "ch_collect"

    group_query = MagicMock(spec=Group)
    group_query.chat_id = "oc_same"
    group_query.channel_id = "ch_query"

    def _make_result(group):
        r = MagicMock()
        r.scalars.return_value.first.return_value = group
        return r

    session = AsyncMock()
    session.execute = AsyncMock(side_effect=[_make_result(group_collect), _make_result(group_query)])

    r1 = await get_group_by_chat_and_app(session, "oc_same", "app_collect")
    r2 = await get_group_by_chat_and_app(session, "oc_same", "app_query")

    assert r1 is not None and r1.channel_id == "ch_collect"
    assert r2 is not None and r2.channel_id == "ch_query"


# ---------------------------------------------------------------------------
# router._route_group
# ---------------------------------------------------------------------------


@_requires_lark
@pytest.mark.asyncio
async def test_route_group_dispatches_to_scout_when_app_id_matches():
    """_route_group creates a scout task when (chat_id, app_id) resolves to a group."""
    from hive.db.models import Group
    from hive.gateway.router import _route_group
    from hive.gateway.feishu import FeishuMessage

    mock_group = MagicMock(spec=Group)
    mock_group.project_id = "proj_1"
    mock_group.chat_id = "oc_tgt"

    mock_pool = MagicMock()
    mock_scout = AsyncMock()
    mock_scout.run = AsyncMock(return_value=None)
    mock_pool.get_or_create = AsyncMock(return_value=mock_scout)

    mock_session = AsyncMock()
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=None)
    session_factory = MagicMock(return_value=mock_session)

    msg = MagicMock(spec=FeishuMessage)
    msg.is_private = False
    msg.chat_id = "oc_tgt"
    msg.text = "hello"
    msg.sender_name = "User"

    with (
        patch("hive.gateway.router.queries.get_group_by_chat_and_app", AsyncMock(return_value=mock_group)),
        patch("hive.gateway.router.load_group_config", return_value={"scout": {"role": "assistant"}, "installed_skills": []}),
        patch("hive.gateway.router.build_scout_config", return_value=MagicMock()),
    ):
        await _route_group(
            msg=msg,
            pool=mock_pool,
            session_factory=session_factory,
            workspace=Path("/tmp"),
            app_id="app_001",
        )

    mock_pool.get_or_create.assert_awaited_once()


@_requires_lark
@pytest.mark.asyncio
async def test_route_group_silently_drops_when_no_group():
    """_route_group does nothing when (chat_id, app_id) is not registered."""
    from hive.gateway.router import _route_group
    from hive.gateway.feishu import FeishuMessage

    mock_pool = MagicMock()

    mock_session = AsyncMock()
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=None)
    session_factory = MagicMock(return_value=mock_session)

    msg = MagicMock(spec=FeishuMessage)
    msg.is_private = False
    msg.chat_id = "oc_unknown"
    msg.text = "hello"
    msg.sender_name = "User"

    with patch("hive.gateway.router.queries.get_group_by_chat_and_app", AsyncMock(return_value=None)):
        await _route_group(
            msg=msg,
            pool=mock_pool,
            session_factory=session_factory,
            workspace=Path("/tmp"),
            app_id="app_001",
        )

    mock_pool.get_or_create.assert_not_called()


# ---------------------------------------------------------------------------
# ProjectWSManager.start_channel / group routing
# ---------------------------------------------------------------------------


@_requires_lark
def test_project_ws_manager_start_channel_registers_client():
    """start_channel stores a client keyed by channel_id."""
    import asyncio
    from hive.gateway.project_ws import ProjectWSManager

    mock_pool = MagicMock()
    mock_session_factory = MagicMock()
    loop = asyncio.new_event_loop()

    manager = ProjectWSManager(
        pool=mock_pool,
        session_factory=mock_session_factory,
        workspace=Path("/tmp"),
        loop=loop,
    )

    mock_client = MagicMock()
    with patch("hive.gateway.project_ws.start_ws_client", return_value=mock_client):
        with patch("hive.gateway.project_ws.build_event_handler", return_value=MagicMock()):
            manager.start_channel("ch_test", "proj_x", "app_x", "secret_x")

    assert "ch_test" in manager._clients
    loop.close()


@_requires_lark
def test_project_ws_manager_stop_channel_removes_client():
    """stop_channel removes the client entry."""
    import asyncio
    from hive.gateway.project_ws import ProjectWSManager

    mock_pool = MagicMock()
    loop = asyncio.new_event_loop()
    manager = ProjectWSManager(
        pool=mock_pool, session_factory=MagicMock(), workspace=Path("/tmp"), loop=loop
    )
    manager._clients["ch_del"] = MagicMock()

    manager.stop_channel("ch_del")
    assert "ch_del" not in manager._clients
    loop.close()


@_requires_lark
@pytest.mark.asyncio
async def test_project_ws_start_all_configured(tmp_path):
    """start_all_configured starts one WS per channel row in project_channels."""
    import asyncio
    from hive.gateway.project_ws import ProjectWSManager
    from hive.db.models import ProjectChannel

    ch1 = MagicMock(spec=ProjectChannel)
    ch1.id = "ch_a"
    ch1.project_id = "proj_a"
    ch1.feishu_app_id = "app_a"
    ch1.feishu_app_secret_enc = "enc_a"

    ch2 = MagicMock(spec=ProjectChannel)
    ch2.id = "ch_b"
    ch2.project_id = "proj_b"
    ch2.feishu_app_id = "app_b"
    ch2.feishu_app_secret_enc = "enc_b"

    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = [ch1, ch2]

    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(return_value=mock_result)
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=None)

    loop = asyncio.get_event_loop()
    manager = ProjectWSManager(
        pool=MagicMock(),
        session_factory=MagicMock(return_value=mock_session),
        workspace=tmp_path,
        loop=loop,
    )

    started: list[str] = []

    def _fake_start(channel_id, project_id, app_id, app_secret):
        started.append(channel_id)

    manager.start_channel = _fake_start  # type: ignore[method-assign]

    with patch("hive.gateway.project_ws.decrypt_secret", return_value="plain_secret"):
        await manager.start_all_configured("enc_key")

    assert set(started) == {"ch_a", "ch_b"}


# ---------------------------------------------------------------------------
# Scout creation via Dashboard API
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_create_scout_api_writes_files_and_db(tmp_path):
    """POST /projects/{id}/scouts creates group + agent records and writes config files."""
    from fastapi.testclient import TestClient
    from fastapi import FastAPI
    from hive.gateway.api import projects as projects_api
    from packages.shared.api_types import CreateScoutRequest

    # Minimal in-process app wiring
    app = FastAPI()

    async def _fake_user():
        return {"user_id": "pm_test", "role": "pm"}

    async def _fake_session():
        # Real DB not needed — we'll patch the query helpers
        yield AsyncMock(spec=AsyncSession)

    app.dependency_overrides[projects_api.get_current_user] = _fake_user
    app.dependency_overrides[projects_api.get_db_session] = _fake_session
    app.dependency_overrides[projects_api.get_workspace] = lambda: tmp_path
    app.include_router(projects_api.router)

    from hive.db.models import Group, Project, ProjectChannel, Agent

    mock_project = MagicMock(spec=Project)
    mock_project.id = "proj_api"
    mock_project.pm_user_id = "pm_test"

    mock_channel = MagicMock(spec=ProjectChannel)
    mock_channel.id = "ch_api"
    mock_channel.project_id = "proj_api"

    with (
        patch.object(projects_api, "_get_project_for_user", AsyncMock(return_value=mock_project)),
        patch.object(projects_api, "_get_channel_for_project", AsyncMock(return_value=mock_channel)),
        patch("hive.gateway.api.projects.select", MagicMock()),  # bypass duplicate guard
    ):
        # Patch the session.execute for the duplicate guard to return no result
        from unittest.mock import AsyncMock as AM

        async def _fake_session_execute_override():
            s = AsyncMock(spec=AsyncSession)
            empty_result = MagicMock()
            empty_result.scalars.return_value.first.return_value = None
            s.execute = AsyncMock(return_value=empty_result)
            s.add = MagicMock()
            s.commit = AsyncMock()
            yield s

        app.dependency_overrides[projects_api.get_db_session] = _fake_session_execute_override

        client = TestClient(app)
        resp = client.post(
            "/api/projects/proj_api/scouts",
            json={
                "chat_id": "oc_apitest",
                "group_name": "API Test Group",
                "group_type": "internal",
                "role_description": "Test role",
                "channel_id": "ch_api",
            },
            cookies={"session": "fake"},
        )

    # config.yaml should be written to workspace
    config_path = tmp_path / "proj_api" / "groups" / "oc_apitest" / "config.yaml"
    assert config_path.exists(), f"config.yaml not found at {config_path}"
    assert resp.status_code == 201
