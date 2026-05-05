"""Tests for multi-channel routing and channel/scout CRUD.

Covers:
- get_group_by_chat_and_app: correct routing by (chat_id, app_id)
- router._route_group: routes to scout only when (chat_id, app_id) matches
- ProjectWSManager: routes group messages to Scout, private to Keeper
- channel API endpoints: create, list, update, delete
- scout API endpoint: create via Dashboard
"""

from __future__ import annotations

import asyncio
import warnings
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import yaml

warnings.filterwarnings(
    "ignore",
    message=r".*websockets\.InvalidStatusCode is deprecated.*",
    category=DeprecationWarning,
)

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
    """Returns None when both the JOIN and the fallback find no matching row."""
    from hive.db.queries import get_group_by_chat_and_app

    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = None

    session = AsyncMock()
    # Two execute calls: primary JOIN + fallback chat_id-only query
    session.execute = AsyncMock(return_value=mock_result)

    result = await get_group_by_chat_and_app(session, "oc_xyz", "app_wrong")
    assert result is None
    assert session.execute.await_count == 2  # JOIN + fallback


@pytest.mark.asyncio
async def test_get_group_by_chat_and_app_does_not_fallback_to_bound_group_with_wrong_app():
    """A channel-bound group must not be returned when the app_id does not match."""
    from hive.db.queries import get_group_by_chat_and_app

    join_miss = MagicMock()
    join_miss.scalars.return_value.first.return_value = None

    fallback_miss = MagicMock()
    fallback_miss.scalars.return_value.first.return_value = None

    session = AsyncMock()
    session.execute = AsyncMock(side_effect=[join_miss, fallback_miss])

    result = await get_group_by_chat_and_app(session, "oc_xyz", "app_wrong")

    assert result is None
    assert session.execute.await_count == 2


@pytest.mark.asyncio
async def test_get_group_by_chat_and_app_null_channel_id_fallback():
    """Returns the group via fallback when channel_id is NULL or mismatched.

    Regression: before the fix, a group with channel_id=NULL would cause
    get_group_by_chat_and_app to return None and silently drop the message.
    """
    from hive.db.models import Group
    from hive.db.queries import get_group_by_chat_and_app

    mock_group = MagicMock(spec=Group)
    mock_group.id = "grp_001"
    mock_group.chat_id = "oc_nolink"
    mock_group.channel_id = None  # NULL — mislinked group

    join_miss = MagicMock()
    join_miss.scalars.return_value.first.return_value = None  # JOIN finds nothing

    fallback_hit = MagicMock()
    fallback_hit.scalars.return_value.first.return_value = mock_group  # fallback finds it

    session = AsyncMock()
    session.execute = AsyncMock(side_effect=[join_miss, fallback_hit])

    result = await get_group_by_chat_and_app(session, "oc_nolink", "app_abc")
    assert result is mock_group, "Expected fallback to return the group with NULL channel_id"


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
    from contextlib import asynccontextmanager

    from hive.db.models import Group
    from hive.gateway.feishu import FeishuMessage
    from hive.gateway.router import _route_group

    mock_group = MagicMock(spec=Group)
    mock_group.project_id = "proj_1"
    mock_group.chat_id = "oc_tgt"
    mock_group.id = "grp_1"
    mock_group.name = "Target Group"
    mock_group.feishu_app_id = "app_001"
    mock_group.im_platform = "feishu"

    get_or_create_calls = 0
    mock_pool = MagicMock()
    mock_scout = MagicMock()
    mock_scout.tools = None

    async def _fake_scout_run(text, sender, session_id=None):
        return None

    mock_scout.run = _fake_scout_run

    async def _fake_get_or_create(config):
        nonlocal get_or_create_calls
        get_or_create_calls += 1
        return mock_scout

    mock_pool.get_or_create = _fake_get_or_create

    mock_feishu = MagicMock()

    session = MagicMock()
    session.commit = AsyncMock()

    @asynccontextmanager
    async def session_factory():
        yield session

    msg = MagicMock(spec=FeishuMessage)
    msg.is_private = False
    msg.chat_id = "oc_tgt"
    msg.text = "hello"
    msg.sender_name = "User"
    msg.message_id = "om_test"
    msg.sender_id = "ou_test"

    async def _fake_get_group_by_chat_and_app(*args, **kwargs):
        return mock_group

    async def _fake_insert_inbox_message(*args, **kwargs):
        return MagicMock(id=1)

    async def _fake_choose_conversation_session(*args, **kwargs):
        return MagicMock(id="sess_1")

    async def _fake_append_conversation_message(*args, **kwargs):
        return None

    async def _fake_mark_inbox_done(*args, **kwargs):
        return None

    async def _fake_mark_inbox_failed(*args, **kwargs):
        return None

    async def _fake_record_deterministic_group_signal(*args, **kwargs):
        return None

    with (
        patch("hive.gateway.router.queries.get_group_by_chat_and_app", new=_fake_get_group_by_chat_and_app),
        patch("hive.gateway.router.queries.insert_inbox_message", new=_fake_insert_inbox_message),
        patch("hive.gateway.router.queries.choose_conversation_session", new=_fake_choose_conversation_session),
        patch("hive.gateway.router.queries.append_conversation_message", new=_fake_append_conversation_message),
        patch("hive.gateway.router.queries.mark_inbox_done", new=_fake_mark_inbox_done),
        patch("hive.gateway.router.queries.mark_inbox_failed", new=_fake_mark_inbox_failed),
        patch("hive.gateway.router._record_deterministic_group_signal", new=_fake_record_deterministic_group_signal),
        patch(
            "hive.gateway.router.load_group_config",
            return_value={
                "scout": {"role": "assistant"},
                "installed_skills": [],
            },
        ),
        patch("hive.gateway.router.build_scout_config", return_value=MagicMock()),
    ):
        await _route_group(
            msg=msg,
            pool=mock_pool,
            feishu=mock_feishu,
            session_factory=session_factory,
            workspace=Path("/tmp"),
            app_id="app_001",
        )

    assert get_or_create_calls == 1


@_requires_lark
@pytest.mark.asyncio
async def test_route_group_silently_drops_when_no_group():
    """_route_group does nothing when (chat_id, app_id) is not registered."""
    from contextlib import asynccontextmanager

    from hive.gateway.feishu import FeishuMessage
    from hive.gateway.router import _route_group

    mock_pool = MagicMock()
    mock_feishu = MagicMock()
    session = MagicMock()

    @asynccontextmanager
    async def session_factory():
        yield session

    msg = MagicMock(spec=FeishuMessage)
    msg.is_private = False
    msg.chat_id = "oc_unknown"
    msg.text = "hello"
    msg.sender_name = "User"

    async def _no_group(*args, **kwargs):
        return None

    with patch("hive.gateway.router.queries.get_group_by_chat_and_app", new=_no_group):
        await _route_group(
            msg=msg,
            pool=mock_pool,
            feishu=mock_feishu,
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
    loop = asyncio.new_event_loop()

    manager = ProjectWSManager(
        pool=mock_pool,
        session_factory=lambda: None,
        workspace=Path("/tmp"),
        loop=loop,
    )

    mock_client = MagicMock()
    dummy_handler = MagicMock()

    def _fake_feishu_client(app_id: str, app_secret: str) -> MagicMock:
        return MagicMock()

    def _fake_start_ws_client(app_id: str, app_secret: str, handler) -> MagicMock:
        assert handler is dummy_handler
        return mock_client

    def _fake_build_event_handler(*args, **kwargs):
        return dummy_handler

    with (
        patch("hive.gateway.feishu.FeishuClient", new=_fake_feishu_client),
        patch("hive.gateway.feishu_ws.start_ws_client", new=_fake_start_ws_client),
        patch("hive.gateway.feishu_ws.build_event_handler", new=_fake_build_event_handler),
    ):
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
    manager = ProjectWSManager(pool=mock_pool, session_factory=MagicMock(), workspace=Path("/tmp"), loop=loop)
    manager._clients["ch_del"] = MagicMock()

    manager.stop_channel("ch_del")
    assert "ch_del" not in manager._clients
    loop.close()


@_requires_lark
@pytest.mark.asyncio
async def test_project_ws_start_all_configured(tmp_path):
    """start_all_configured starts one WS per channel row in project_channels."""
    import asyncio
    from contextlib import asynccontextmanager

    from hive.db.models import ProjectChannel
    from hive.gateway.project_ws import ProjectWSManager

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

    mock_session = MagicMock()
    mock_session.execute = AsyncMock(return_value=mock_result)

    @asynccontextmanager
    async def _session_factory():
        yield mock_session

    loop = asyncio.get_event_loop()
    manager = ProjectWSManager(
        pool=MagicMock(),
        session_factory=_session_factory,
        workspace=tmp_path,
        loop=loop,
    )

    started: list[str] = []

    def _fake_start(channel_id, project_id, app_id, app_secret, **kwargs):
        started.append(channel_id)

    manager.start_channel = _fake_start  # type: ignore[method-assign]

    with patch("hive.gateway.crypto.decrypt_secret", return_value="plain_secret"):
        await manager.start_all_configured("enc_key")

    assert set(started) == {"ch_a", "ch_b"}


# ---------------------------------------------------------------------------
# Regression #39-a: project_ws.on_message routes group msgs to Scout, not Keeper
# ---------------------------------------------------------------------------


@_requires_lark
@pytest.mark.asyncio
async def test_project_ws_group_message_routes_to_scout_not_keeper():
    """Group message received by project WS → _handle_group called, NOT _handle_private.

    Regression: before the fix, on_message lacked an is_private check and
    unconditionally called _handle_private (Keeper), silently ignoring Scout routing.
    """
    import asyncio

    from hive.gateway.feishu import FeishuMessage
    from hive.gateway.project_ws import ProjectWSManager
    from hive.tracing import get_trace_id

    captured_on_message: list = []

    def _fake_build_event_handler(encrypt_key, verification_token, on_message, on_card_action, loop):
        captured_on_message.append(on_message)
        return MagicMock()

    loop = asyncio.get_event_loop()
    manager = ProjectWSManager(
        pool=MagicMock(),
        session_factory=lambda: None,
        workspace=Path("/tmp"),
        loop=loop,
    )

    def _fake_feishu_client(app_id: str, app_secret: str) -> MagicMock:
        return MagicMock()

    def _fake_start_ws_client(app_id: str, app_secret: str, handler) -> MagicMock:
        return MagicMock()

    with (
        patch("hive.gateway.feishu.FeishuClient", new=_fake_feishu_client),
        patch("hive.gateway.feishu_ws.build_event_handler", new=_fake_build_event_handler),
        patch("hive.gateway.feishu_ws.start_ws_client", new=_fake_start_ws_client),
    ):
        manager.start_channel("ch_grp", "proj_g", "app_g", "secret_g", is_keeper=True)

    assert captured_on_message, "build_event_handler was not called"
    on_message = captured_on_message[0]

    group_msg = MagicMock(spec=FeishuMessage)
    group_msg.is_private = False
    group_msg.chat_id = "oc_group"
    group_msg.text = "hello scout"
    group_msg.sender_name = "User"
    group_msg.message_id = "msg_001"

    handle_group_calls: list = []
    handle_private_calls: list = []

    async def _fake_handle_group(**kwargs):
        handle_group_calls.append((kwargs, get_trace_id()))

    async def _fake_handle_private(**kwargs):
        handle_private_calls.append(kwargs)

    with (
        patch("hive.gateway.project_ws._handle_group", new=_fake_handle_group),
        patch("hive.gateway.project_ws._handle_private", new=_fake_handle_private),
    ):
        await on_message(group_msg)

    assert len(handle_group_calls) == 1, "Expected _handle_group to be called once"
    assert len(handle_private_calls) == 0, "Expected _handle_private NOT to be called for group msg"
    assert handle_group_calls[0][1] != ""


@_requires_lark
@pytest.mark.asyncio
async def test_project_ws_private_message_routes_to_keeper_not_scout():
    """Private message received by project WS (is_keeper=True) → _handle_private called."""
    import asyncio

    from hive.gateway.feishu import FeishuMessage
    from hive.gateway.project_ws import ProjectWSManager
    from hive.tracing import get_trace_id

    captured_on_message: list = []

    def _fake_build_event_handler(encrypt_key, verification_token, on_message, on_card_action, loop):
        captured_on_message.append(on_message)
        return MagicMock()

    loop = asyncio.get_event_loop()
    manager = ProjectWSManager(
        pool=MagicMock(),
        session_factory=lambda: None,
        workspace=Path("/tmp"),
        loop=loop,
    )

    def _fake_feishu_client(app_id: str, app_secret: str) -> MagicMock:
        return MagicMock()

    def _fake_start_ws_client(app_id: str, app_secret: str, handler) -> MagicMock:
        return MagicMock()

    with (
        patch("hive.gateway.feishu.FeishuClient", new=_fake_feishu_client),
        patch("hive.gateway.feishu_ws.build_event_handler", new=_fake_build_event_handler),
        patch("hive.gateway.feishu_ws.start_ws_client", new=_fake_start_ws_client),
    ):
        manager.start_channel("ch_keeper", "proj_k", "app_k", "secret_k", is_keeper=True)

    on_message = captured_on_message[0]

    private_msg = MagicMock(spec=FeishuMessage)
    private_msg.is_private = True
    private_msg.chat_id = "p2p_chat"
    private_msg.text = "hello keeper"
    private_msg.sender_name = "PM"
    private_msg.message_id = "msg_002"

    handle_group_calls: list = []
    handle_private_calls: list = []

    async def _fake_handle_group(**kwargs):
        handle_group_calls.append(kwargs)

    async def _fake_handle_private(**kwargs):
        handle_private_calls.append((kwargs, get_trace_id()))

    with (
        patch("hive.gateway.project_ws._handle_group", new=_fake_handle_group),
        patch("hive.gateway.project_ws._handle_private", new=_fake_handle_private),
    ):
        await on_message(private_msg)

    assert len(handle_private_calls) == 1, "Expected _handle_private to be called once"
    assert len(handle_group_calls) == 0, "Expected _handle_group NOT to be called for private msg"
    assert handle_private_calls[0][1] != ""


@_requires_lark
@pytest.mark.asyncio
async def test_project_ws_private_message_ignored_for_scout_only_channel():
    """Private messages to a Scout-only bot must be ignored completely."""
    import asyncio

    from hive.gateway.feishu import FeishuMessage
    from hive.gateway.project_ws import ProjectWSManager

    captured_on_message: list = []

    def _fake_build_event_handler(encrypt_key, verification_token, on_message, on_card_action, loop):
        captured_on_message.append(on_message)
        return MagicMock()

    loop = asyncio.get_event_loop()
    manager = ProjectWSManager(
        pool=MagicMock(),
        session_factory=lambda: None,
        workspace=Path("/tmp"),
        loop=loop,
    )

    def _fake_feishu_client(app_id: str, app_secret: str) -> MagicMock:
        return MagicMock()

    def _fake_start_ws_client(app_id: str, app_secret: str, handler) -> MagicMock:
        return MagicMock()

    with (
        patch("hive.gateway.feishu.FeishuClient", new=_fake_feishu_client),
        patch("hive.gateway.feishu_ws.build_event_handler", new=_fake_build_event_handler),
        patch("hive.gateway.feishu_ws.start_ws_client", new=_fake_start_ws_client),
    ):
        manager.start_channel("ch_scout", "proj_s", "app_s", "secret_s", is_keeper=False)

    on_message = captured_on_message[0]

    private_msg = MagicMock(spec=FeishuMessage)
    private_msg.is_private = True
    private_msg.chat_id = "p2p_chat"
    private_msg.text = "hello scout"
    private_msg.sender_name = "User"
    private_msg.sender_id = "ou_user"
    private_msg.message_id = "msg_private_scout"

    group_calls = 0
    private_calls = 0

    async def _fake_handle_group(**kwargs):
        nonlocal group_calls
        group_calls += 1

    async def _fake_handle_private(**kwargs):
        nonlocal private_calls
        private_calls += 1

    with (
        patch("hive.gateway.project_ws._handle_group", new=_fake_handle_group),
        patch("hive.gateway.project_ws._handle_private", new=_fake_handle_private),
    ):
        await on_message(private_msg)

    assert group_calls == 0
    assert private_calls == 0


@_requires_lark
@pytest.mark.asyncio
async def test_project_ws_private_message_rejects_sender_not_bound_to_project_pm():
    from hive.gateway.project_ws import _handle_private

    msg = MagicMock()
    msg.chat_id = "p2p_chat"
    msg.sender_id = "ou_intruder"
    msg.sender_name = "Intruder"
    msg.text = "hello keeper"
    msg.message_id = "msg_intruder"

    pool = MagicMock()
    feishu = AsyncMock()
    session = AsyncMock()
    session.__aenter__ = AsyncMock(return_value=session)
    session.__aexit__ = AsyncMock(return_value=None)
    session_factory = MagicMock(return_value=session)

    project = MagicMock()
    project.id = "proj_secure"
    pm_binding = MagicMock()
    pm_binding.username = "pm_bob"
    pm_binding.feishu_user_id = "ou_pm_bob"
    pm_binding.provider = "feishu"
    pm_binding.external_user_id = "ou_pm_bob"

    with patch("hive.gateway.project_ws.queries.get_project_pm_binding", AsyncMock(return_value=(project, pm_binding))):
        await _handle_private(
            msg=msg,
            project_id="proj_secure",
            pool=pool,
            feishu=feishu,
            workspace=Path("/tmp"),
            session_factory=session_factory,
        )

    pool.get_or_create.assert_not_called()
    feishu.send_text.assert_awaited_once()
    sent_text = feishu.send_text.await_args.args[1]
    assert "bound to a different PM account" in sent_text


@_requires_lark
@pytest.mark.asyncio
async def test_project_ws_private_pair_command_binds_feishu_user():
    from hive.gateway.project_ws import _handle_private

    msg = MagicMock()
    msg.chat_id = "p2p_chat"
    msg.sender_id = "ou_pm_bob_real"
    msg.sender_name = "Bob"
    msg.text = "pair ABC123DEF456"
    msg.message_id = "msg_pair"

    pool = MagicMock()
    feishu = AsyncMock()
    session = AsyncMock()
    session.__aenter__ = AsyncMock(return_value=session)
    session.__aexit__ = AsyncMock(return_value=None)
    session.commit = AsyncMock()
    session_factory = MagicMock(return_value=session)

    project = MagicMock()
    project.id = "proj_secure"
    pm_binding = MagicMock()
    pm_binding.username = "pm_bob"
    pm_binding.feishu_user_id = None
    pm_binding.provider = None
    pm_binding.external_user_id = None

    code_row = MagicMock()
    code_row.username = "pm_bob"
    code_row.used_at = None
    code_row.expires_at = datetime.max.replace(tzinfo=None)

    with (
        patch("hive.gateway.project_ws.queries.get_project_pm_binding", AsyncMock(return_value=(project, pm_binding))),
        patch("hive.gateway.project_ws.queries.get_keeper_pairing_code", AsyncMock(return_value=code_row)),
    ):
        await _handle_private(
            msg=msg,
            project_id="proj_secure",
            pool=pool,
            feishu=feishu,
            workspace=Path("/tmp"),
            session_factory=session_factory,
        )

    assert pm_binding.feishu_user_id == "ou_pm_bob_real"
    assert pm_binding.provider == "feishu"
    assert pm_binding.external_user_id == "ou_pm_bob_real"
    assert code_row.used_by_feishu_user_id == "ou_pm_bob_real"
    assert code_row.used_by_provider == "feishu"
    assert code_row.used_by_external_user_id == "ou_pm_bob_real"
    session.commit.assert_awaited_once()
    pool.get_or_create.assert_not_called()
    feishu.send_text.assert_awaited_once()
    sent_text = feishu.send_text.await_args.args[1]
    assert "Pairing successful" in sent_text


@pytest.mark.asyncio
async def test_project_ws_group_message_records_deterministic_signal_before_scout():
    """Project-channel Feishu group messages are persisted before Scout LLM routing."""
    from contextlib import asynccontextmanager

    from hive.channels import ConversationKind, InboundMessage
    from hive.gateway.project_ws import _handle_group

    group = SimpleNamespace(
        id="grp_1",
        project_id="proj_1",
        chat_id="oc_live",
        name="Live Proof",
    )
    session = MagicMock()
    session.commit = AsyncMock()

    @asynccontextmanager
    async def session_factory():
        yield session

    msg = InboundMessage(
        provider="feishu",
        conversation_kind=ConversationKind.GROUP,
        conversation_id="oc_live",
        message_id="om_live",
        sender_id="ou_sender",
        sender_display_name="Sender",
        text="project ws deterministic proof marker",
    )

    signal_calls: list[dict[str, object]] = []

    async def _fake_record_deterministic_group_signal(**kwargs):
        signal_calls.append(kwargs)

    async def _fake_get_group_by_chat_and_app(*args, **kwargs):
        return group

    async def _fake_insert_inbox_message(*args, **kwargs):
        return SimpleNamespace(id=1)

    async def _fake_choose_conversation_session(*args, **kwargs):
        return SimpleNamespace(id="sess_1")

    async def _fake_append_conversation_message(*args, **kwargs):
        return None

    async def _fake_mark_inbox_done(*args, **kwargs):
        return None

    async def _fake_mark_inbox_failed(*args, **kwargs):
        return None

    async def _fake_bind_trace_llm_usage_to_session(*args, **kwargs):
        return None

    async def _fake_get_conversation_session(*args, **kwargs):
        return None

    scout = MagicMock()
    scout.tools = None
    scout.run = AsyncMock(return_value="ack")
    pool = MagicMock()
    pool.get_or_create = AsyncMock(return_value=scout)
    feishu = MagicMock()
    feishu.add_reaction = AsyncMock(return_value=None)
    feishu.remove_reaction = AsyncMock()
    feishu.send_text = AsyncMock()

    with (
        patch("hive.gateway.project_ws.record_deterministic_group_signal", new=_fake_record_deterministic_group_signal),
        patch("hive.gateway.project_ws.queries.get_group_by_chat_and_app", new=_fake_get_group_by_chat_and_app),
        patch("hive.gateway.project_ws.queries.insert_inbox_message", new=_fake_insert_inbox_message),
        patch("hive.gateway.project_ws.queries.choose_conversation_session", new=_fake_choose_conversation_session),
        patch("hive.gateway.project_ws.queries.append_conversation_message", new=_fake_append_conversation_message),
        patch("hive.gateway.project_ws.queries.mark_inbox_done", new=_fake_mark_inbox_done),
        patch("hive.gateway.project_ws.queries.mark_inbox_failed", new=_fake_mark_inbox_failed),
        patch(
            "hive.gateway.project_ws.queries.bind_trace_llm_usage_to_session",
            new=_fake_bind_trace_llm_usage_to_session,
        ),
        patch("hive.gateway.project_ws.queries.get_conversation_session", new=_fake_get_conversation_session),
        patch("hive.config.load_group_config", return_value={"scout": {"role": "assistant"}}),
        patch("hive.config.load_project_config", return_value={}),
        patch(
            "hive.gateway.project_ws.resolve_scout_ai_settings",
            AsyncMock(return_value=SimpleNamespace(effective_profile="default", effective_source="project")),
        ),
        patch("hive.gateway.project_ws.llm_config_from_effective_settings", return_value=MagicMock()),
        patch("hive.agent.config.build_scout_config", return_value=SimpleNamespace(agent_id="scout:proj_1:grp_1")),
    ):
        await _handle_group(
            msg=msg,
            app_id="cli_app",
            pool=pool,
            feishu=feishu,
            session_factory=session_factory,
            workspace=Path("/tmp"),
        )
        await asyncio.sleep(0)

    assert len(signal_calls) == 1
    assert signal_calls[0]["group_row"] is group
    recorded_msg = signal_calls[0]["msg"]
    assert isinstance(recorded_msg, InboundMessage)
    assert recorded_msg.message_id == "om_live"
    pool.get_or_create.assert_awaited_once()


# ---------------------------------------------------------------------------
# Scout creation via Dashboard API
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_create_scout_api_writes_files_and_db(tmp_path):
    """POST /projects/{id}/scouts creates group + agent records and writes config files."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from hive.gateway.api import projects as projects_api

    # Minimal in-process app wiring
    app = FastAPI()

    async def _fake_user():
        return {"user_id": "pm_test", "role": "pm"}

    async def _fake_session():
        # Real DB not needed — we'll patch the query helpers
        session = MagicMock()
        session.execute = AsyncMock()
        session.commit = AsyncMock()
        session.add = MagicMock()
        yield session

    app.dependency_overrides[projects_api.get_current_user] = _fake_user
    app.dependency_overrides[projects_api.get_db_session] = _fake_session
    app.dependency_overrides[projects_api.get_workspace] = lambda: tmp_path
    app.include_router(projects_api.router)

    from hive.db.models import Project, ProjectChannel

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

        async def _fake_session_execute_override():
            s = MagicMock()
            empty_result = MagicMock()
            empty_result.scalars.return_value.first.return_value = None
            s.execute = AsyncMock(return_value=empty_result)
            s.add = MagicMock()
            s.commit = AsyncMock()
            yield s

        app.dependency_overrides[projects_api.get_db_session] = _fake_session_execute_override

        client = TestClient(app)
        client.cookies.set("session", "fake")
        resp = client.post(
            "/api/projects/proj_api/scouts",
            json={
                "chat_id": "oc_apitest",
                "group_name": "API Test Group",
                "group_type": "internal",
                "role_description": "Test role",
                "channel_id": "ch_api",
            },
        )

    # config.yaml should be written to workspace
    config_path = tmp_path / "proj_api" / "groups" / "oc_apitest" / "config.yaml"
    assert config_path.exists(), f"config.yaml not found at {config_path}"
    saved_config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert saved_config["scout"]["role"] == "Test role"
    assert "llm" not in saved_config["scout"]
    assert resp.status_code == 201


@pytest.mark.asyncio
async def test_update_scout_chat_id_and_channel_simultaneously(tmp_path):
    """PATCH /projects/{id}/scouts/{chat_id} — changing chat_id + channel_id in one request.

    Regression: when Scout B (channel C1) wants to adopt chat_id already used by Scout A
    (channel C1) while also switching to channel C2, the flush must use the NEW channel_id
    so UNIQUE(chat_id, channel_id) is evaluated against (new_chat_id, C2), not (new_chat_id, C1).
    """
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from hive.gateway.api import projects as projects_api

    app = FastAPI()

    async def _fake_user():
        return {"user_id": "pm_test", "role": "pm"}

    mock_project = MagicMock()
    mock_project.id = "proj_x"
    mock_project.pm_user_id = "pm_test"

    mock_channel_c2 = MagicMock()
    mock_channel_c2.id = "ch_c2"
    mock_channel_c2.project_id = "proj_x"

    from datetime import UTC, datetime

    # Scout B: currently chat_id="oc_old", channel_id="ch_c1"
    mock_group = MagicMock()
    mock_group.id = "grp_b"
    mock_group.project_id = "proj_x"
    mock_group.chat_id = "oc_old"
    mock_group.channel_id = "ch_c1"
    mock_group.name = "Group B"
    mock_group.group_type = "internal"
    mock_group.config_path = "projects/proj_x/groups/oc_old/config.yaml"
    mock_group.created_at = datetime(2025, 1, 1, tzinfo=UTC)
    mock_group.role_description = None

    empty_result = MagicMock()
    empty_result.scalars.return_value.first.return_value = None

    group_result = MagicMock()
    group_result.scalars.return_value.first.return_value = mock_group

    execute_calls: list[MagicMock] = []

    async def _fake_session_gen():
        s = MagicMock()

        async def _execute(stmt):
            execute_calls.append(stmt)
            # First call: look up the group by chat_id → return mock_group
            if len(execute_calls) == 1:
                return group_result
            # All subsequent calls (dup check, agent update): return empty
            return empty_result

        s.execute = _execute
        s.add = MagicMock()
        s.flush = AsyncMock()
        s.commit = AsyncMock()
        s.rollback = AsyncMock()
        yield s

    app.dependency_overrides[projects_api.get_current_user] = _fake_user
    app.dependency_overrides[projects_api.get_db_session] = _fake_session_gen
    app.dependency_overrides[projects_api.get_workspace] = lambda: tmp_path

    # Write a stub config.yaml so the disk update doesn't fail
    config_dir = tmp_path / "proj_x" / "groups" / "oc_old"
    config_dir.mkdir(parents=True)
    (config_dir / "config.yaml").write_text("role_description: old\n")

    app.include_router(projects_api.router)

    with (
        patch.object(projects_api, "_get_project_for_user", AsyncMock(return_value=mock_project)),
        patch.object(projects_api, "_get_channel_for_project", AsyncMock(return_value=mock_channel_c2)),
    ):
        client = TestClient(app)
        client.cookies.set("session", "fake")
        resp = client.patch(
            "/api/projects/proj_x/scouts/oc_old",
            json={"chat_id": "oc_new", "channel_id": "ch_c2"},
        )

    assert resp.status_code == 200, resp.text
    # channel_id must be updated to ch_c2 before the flush so the constraint
    # sees (oc_new, ch_c2), not (oc_new, ch_c1).
    assert mock_group.channel_id == "ch_c2"
    assert mock_group.chat_id == "oc_new"
    # Config directory must be moved to the new chat_id path so load_group_config
    # can find config.yaml after the rename.  Without the fix, the Scout silently
    # fails to reply because NotFoundError is swallowed in _run_scout.
    assert not (tmp_path / "proj_x" / "groups" / "oc_old").exists(), "old dir should be gone"
    assert (tmp_path / "proj_x" / "groups" / "oc_new" / "config.yaml").exists(), "config missing at new path"
