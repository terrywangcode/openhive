"""Tests for WAL (write-ahead log) behaviour in router.py.

Verifies that:
- inbox is written before agent dispatch
- inbox is marked done after success
- inbox is marked failed on exception
- duplicate message_id (insert returns None) prevents agent call
- empty message_id skips WAL entirely
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# lark_oapi is required transitively — skip all tests if not installed
try:
    from hive.gateway.feishu import FeishuMessage
    from hive.gateway.router import route_message

    _HAS_LARK = True
except ImportError:
    _HAS_LARK = False

_requires_lark = pytest.mark.skipif(not _HAS_LARK, reason="lark_oapi not installed")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _private_msg(message_id: str = "om_001", text: str = "hello") -> FeishuMessage:
    return FeishuMessage(
        message_id=message_id,
        chat_id="p2p_alice",
        sender_id="ou_alice",
        sender_name="Alice",
        text=text,
        is_private=True,
        raw={},
    )


def _group_msg(message_id: str = "om_grp_001", text: str = "hi group") -> FeishuMessage:
    return FeishuMessage(
        message_id=message_id,
        chat_id="oc_group",
        sender_id="ou_alice",
        sender_name="Alice",
        text=text,
        is_private=False,
        raw={},
    )


def _project_row() -> MagicMock:
    p = MagicMock()
    p.id = "proj_test"
    p.pm_user_id = "ou_alice"
    return p


def _project_binding_row(feishu_user_id: str = "ou_alice") -> MagicMock:
    binding = MagicMock()
    binding.feishu_user_id = feishu_user_id
    binding.provider = "feishu"
    binding.external_user_id = feishu_user_id
    return binding


def _group_row() -> MagicMock:
    g = MagicMock()
    g.id = "grp_uuid"
    g.chat_id = "oc_group"
    g.project_id = "proj_test"
    g.channel_id = "ch_001"
    g.feishu_app_id = None
    g.im_platform = "feishu"
    return g


def _conversation_row() -> MagicMock:
    row = MagicMock()
    row.id = "sess_1"
    row.project_id = "proj_test"
    row.agent_id = "keeper:proj_test"
    row.agent_role = "keeper"
    row.source = "feishu_private"
    row.counterparty_id = "ou_alice"
    row.counterparty_name = "Alice"
    row.group_id = None
    row.status = "active"
    row.message_count = 1
    row.started_at = None
    row.last_message_at = None
    row.last_trace_id = ""
    return row


def _stub_transcript_queries(mock_q) -> None:
    conversation = _conversation_row()
    mock_q.choose_conversation_session = AsyncMock(return_value=conversation)
    mock_q.append_conversation_message = AsyncMock()
    mock_q.get_conversation_session = AsyncMock(return_value=conversation)


def _make_session_factory(inbox_row: MagicMock | None = None) -> tuple[MagicMock, MagicMock]:
    """Return (session_factory, session_mock). inbox_row is what insert returns."""
    inbox_row = inbox_row if inbox_row is not None else MagicMock(id=99)
    session = AsyncMock()
    session.__aenter__ = AsyncMock(return_value=session)
    session.__aexit__ = AsyncMock(return_value=None)
    session_factory = MagicMock(return_value=session)
    return session_factory, session


@pytest.fixture
def deps(tmp_path):
    pool = MagicMock()
    pool.get_or_create = AsyncMock(
        return_value=MagicMock(
            run=AsyncMock(return_value="ok"),
            tools=None,
        )
    )
    gateway_bot = MagicMock()
    gateway_bot.handle = AsyncMock()
    gateway_bot.try_handle_invite_code = AsyncMock(return_value=False)
    auth = MagicMock()
    auth.is_authorized = AsyncMock(return_value=True)
    feishu = MagicMock()
    feishu.reply = AsyncMock()
    feishu.send_text = AsyncMock()

    session_factory, session = _make_session_factory()

    return {
        "pool": pool,
        "gateway_bot": gateway_bot,
        "auth": auth,
        "feishu": feishu,
        "session_factory": session_factory,
        "workspace": tmp_path,
    }


# ---------------------------------------------------------------------------
# Keeper WAL tests
# ---------------------------------------------------------------------------


@_requires_lark
@pytest.mark.asyncio
async def test_router_keeper_persists_before_dispatch(deps):
    """insert_inbox_message is called before agent.run() (the actual dispatch)."""
    call_order: list[str] = []
    inbox_row = MagicMock(id=1)

    async def _fake_insert(*args, **kwargs):
        call_order.append("insert")
        return inbox_row

    agent_mock = MagicMock()

    async def _fake_run(*args, **kwargs):
        call_order.append("agent_run")
        return "reply"

    agent_mock.run = _fake_run
    agent_mock.tools = None
    deps["pool"].get_or_create = AsyncMock(return_value=agent_mock)

    with (
        patch("hive.gateway.router.queries") as mock_q,
        patch("hive.gateway.router.load_project_config", return_value={}),
        patch("hive.gateway.router.build_keeper_config", return_value=MagicMock()),
    ):
        mock_q.list_project_pm_bindings_for_external_identity = AsyncMock(
            return_value=[(_project_row(), _project_binding_row())]
        )
        mock_q.insert_inbox_message = _fake_insert
        mock_q.mark_inbox_done = AsyncMock()
        mock_q.mark_inbox_failed = AsyncMock()
        _stub_transcript_queries(mock_q)

        await route_message(_private_msg(), **deps)
        await asyncio.sleep(0)

    assert call_order[0] == "insert", "WAL insert must happen before agent dispatch"
    assert "agent_run" in call_order


@_requires_lark
@pytest.mark.asyncio
async def test_router_keeper_marks_done_after_success(deps):
    inbox_row = MagicMock(id=5)

    with (
        patch("hive.gateway.router.queries") as mock_q,
        patch("hive.gateway.router.load_project_config", return_value={}),
        patch("hive.gateway.router.build_keeper_config", return_value=MagicMock()),
    ):
        mock_q.list_project_pm_bindings_for_external_identity = AsyncMock(
            return_value=[(_project_row(), _project_binding_row())]
        )
        mock_q.insert_inbox_message = AsyncMock(return_value=inbox_row)
        mock_q.mark_inbox_done = AsyncMock()
        mock_q.mark_inbox_failed = AsyncMock()
        _stub_transcript_queries(mock_q)

        await route_message(_private_msg(), **deps)
        await asyncio.sleep(0)

    mock_q.mark_inbox_done.assert_awaited_once_with(deps["session_factory"].return_value.__aenter__.return_value, 5)


@_requires_lark
@pytest.mark.asyncio
async def test_router_keeper_marks_failed_on_exception(deps):
    inbox_row = MagicMock(id=6)
    agent_mock = MagicMock()
    agent_mock.run = AsyncMock(side_effect=RuntimeError("boom"))
    agent_mock.tools = None
    deps["pool"].get_or_create = AsyncMock(return_value=agent_mock)

    with (
        patch("hive.gateway.router.queries") as mock_q,
        patch("hive.gateway.router.load_project_config", return_value={}),
        patch("hive.gateway.router.build_keeper_config", return_value=MagicMock()),
    ):
        mock_q.list_project_pm_bindings_for_external_identity = AsyncMock(
            return_value=[(_project_row(), _project_binding_row())]
        )
        mock_q.insert_inbox_message = AsyncMock(return_value=inbox_row)
        mock_q.mark_inbox_done = AsyncMock()
        mock_q.mark_inbox_failed = AsyncMock()
        _stub_transcript_queries(mock_q)

        await route_message(_private_msg(), **deps)
        await asyncio.sleep(0)

    mock_q.mark_inbox_failed.assert_awaited_once()
    _, kwargs = mock_q.mark_inbox_failed.call_args
    assert "boom" in kwargs.get("error_message", "") or "boom" in str(mock_q.mark_inbox_failed.call_args)


# ---------------------------------------------------------------------------
# Scout WAL tests
# ---------------------------------------------------------------------------


@_requires_lark
@pytest.mark.asyncio
async def test_router_scout_persists_before_dispatch(deps):
    """insert_inbox_message is called before agent.run() (the actual dispatch)."""
    call_order: list[str] = []
    inbox_row = MagicMock(id=10)

    async def _fake_insert(*args, **kwargs):
        call_order.append("insert")
        return inbox_row

    agent_mock = MagicMock()

    async def _fake_run(*args, **kwargs):
        call_order.append("agent_run")
        return "reply"

    agent_mock.run = _fake_run
    agent_mock.tools = None
    deps["pool"].get_or_create = AsyncMock(return_value=agent_mock)

    with (
        patch("hive.gateway.router.queries") as mock_q,
        patch("hive.gateway.router.load_group_config", return_value={}),
        patch("hive.gateway.router.build_scout_config", return_value=MagicMock()),
    ):
        mock_q.get_group_by_chat_id = AsyncMock(return_value=_group_row())
        mock_q.get_group_by_chat_and_app = AsyncMock(return_value=_group_row())
        mock_q.insert_inbox_message = _fake_insert
        mock_q.mark_inbox_done = AsyncMock()
        mock_q.mark_inbox_failed = AsyncMock()
        _stub_transcript_queries(mock_q)

        await route_message(_group_msg(), **deps)
        await asyncio.sleep(0)

    assert call_order[0] == "insert", "WAL insert must happen before agent dispatch"
    assert "agent_run" in call_order


@_requires_lark
@pytest.mark.asyncio
async def test_router_scout_dedup_skips_dispatch(deps):
    """When insert returns None (duplicate), agent.run() must NOT be called.

    Note: pool.get_or_create IS called (scout is created before WAL check),
    but the background task with agent.run() must not be scheduled.
    """
    scout_mock = MagicMock()
    scout_mock.run = AsyncMock(return_value="reply")
    scout_mock.tools = None
    deps["pool"].get_or_create = AsyncMock(return_value=scout_mock)

    with (
        patch("hive.gateway.router.queries") as mock_q,
        patch("hive.gateway.router.load_group_config", return_value={}),
        patch("hive.gateway.router.build_scout_config", return_value=MagicMock()),
    ):
        mock_q.get_group_by_chat_id = AsyncMock(return_value=_group_row())
        mock_q.get_group_by_chat_and_app = AsyncMock(return_value=_group_row())
        mock_q.insert_inbox_message = AsyncMock(return_value=None)  # duplicate
        mock_q.mark_inbox_done = AsyncMock()
        mock_q.mark_inbox_failed = AsyncMock()
        _stub_transcript_queries(mock_q)

        msg = _group_msg(message_id="om_dup_001")
        await route_message(msg, **deps)
        await asyncio.sleep(0)

    scout_mock.run.assert_not_called()


@_requires_lark
@pytest.mark.asyncio
async def test_router_skips_wal_when_message_id_empty(deps):
    """Empty message_id → no DB insert, agent still called."""
    with (
        patch("hive.gateway.router.queries") as mock_q,
        patch("hive.gateway.router.load_project_config", return_value={}),
        patch("hive.gateway.router.build_keeper_config", return_value=MagicMock()),
    ):
        mock_q.list_project_pm_bindings_for_external_identity = AsyncMock(
            return_value=[(_project_row(), _project_binding_row())]
        )
        mock_q.insert_inbox_message = AsyncMock()
        mock_q.mark_inbox_done = AsyncMock()
        mock_q.mark_inbox_failed = AsyncMock()
        _stub_transcript_queries(mock_q)

        # message_id="" — WAL must be skipped
        msg = _private_msg(message_id="")
        await route_message(msg, **deps)
        await asyncio.sleep(0)

    mock_q.insert_inbox_message.assert_not_called()
    deps["pool"].get_or_create.assert_called_once()
