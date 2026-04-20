"""Tests for _recover_pending_messages startup recovery in main.py."""

from __future__ import annotations

import asyncio
from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hive.gateway.dingtalk import DingTalkIMAdapter, DingTalkWebhookCache

# hive.main imports lark_oapi transitively — skip tests if it is not installed
try:
    from hive.main import _recover_interrupted_agent_runs, _recover_pending_messages

    _HAS_LARK = True
except ImportError:
    _HAS_LARK = False
    _recover_interrupted_agent_runs = None  # type: ignore[assignment]
    _recover_pending_messages = None  # type: ignore[assignment]

_requires_lark = pytest.mark.skipif(not _HAS_LARK, reason="lark_oapi not installed")


def _make_keeper_row(**overrides) -> MagicMock:
    row = MagicMock()
    row.id = 1
    row.feishu_message_id = "om_k001"
    row.provider = "feishu"
    row.source = "feishu_private"
    row.message_source_id = "om_k001"
    row.chat_id = "p2p_alice"
    row.sender_id = "ou_alice"
    row.sender_name = "Alice"
    row.text = "hello keeper"
    row.is_private = True
    row.role = "keeper"
    row.project_id = "proj_1"
    row.group_id = None
    for k, v in overrides.items():
        setattr(row, k, v)
    return row


def _make_scout_row(**overrides) -> MagicMock:
    row = MagicMock()
    row.id = 2
    row.feishu_message_id = "om_s001"
    row.provider = "feishu"
    row.source = "feishu_group"
    row.message_source_id = "om_s001"
    row.chat_id = "oc_group"
    row.sender_id = "ou_bob"
    row.sender_name = "Bob"
    row.text = "hello scout"
    row.is_private = False
    row.role = "scout"
    row.project_id = "proj_1"
    row.group_id = "grp_1"
    for k, v in overrides.items():
        setattr(row, k, v)
    return row


def _make_session_factory(rows: list) -> MagicMock:
    session = AsyncMock()
    session.__aenter__ = AsyncMock(return_value=session)
    session.__aexit__ = AsyncMock(return_value=None)
    session_factory = MagicMock(return_value=session)
    return session_factory


class _ScalarResult:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows


class _ExecuteResult:
    def __init__(self, rows=None, scalar_value=None):
        self._rows = rows if rows is not None else []
        self._scalar_value = scalar_value

    def scalars(self):
        return _ScalarResult(self._rows)

    def scalar_one_or_none(self):
        return self._scalar_value


@_requires_lark
@pytest.mark.asyncio
async def test_recover_keeper_message(tmp_path):
    """Pending keeper row → keeper.run() called + mark_inbox_done."""
    rows = [_make_keeper_row()]
    session_factory = _make_session_factory(rows)

    agent_mock = MagicMock()
    agent_mock.run = AsyncMock(return_value="recovered reply")

    pool = MagicMock()
    pool.get_or_create = AsyncMock(return_value=agent_mock)

    feishu_client = MagicMock()
    feishu_client.send_text = AsyncMock()

    with (
        patch("hive.main.queries") as mock_q,
        patch("hive.main.load_project_config", return_value={}),
        patch("hive.main.build_keeper_config", return_value=MagicMock()),
    ):
        mock_q.get_pending_inbox_messages = AsyncMock(return_value=rows)
        mock_q.mark_inbox_done = AsyncMock()
        mock_q.mark_inbox_failed = AsyncMock()

        await _recover_pending_messages(
            session_factory=session_factory,
            pool=pool,
            workspace=tmp_path,
            im_adapters={"feishu": feishu_client},
        )
        await asyncio.sleep(0)

    agent_mock.run.assert_awaited_once_with("hello keeper", sender="Alice")
    feishu_client.send_text.assert_awaited_once_with("p2p_alice", "recovered reply")
    mock_q.mark_inbox_done.assert_awaited_once()


@_requires_lark
@pytest.mark.asyncio
async def test_recover_scout_message(tmp_path):
    """Pending scout row → scout.run() called + mark_inbox_done."""
    rows = [_make_scout_row()]
    session_factory = _make_session_factory(rows)

    agent_mock = MagicMock()
    agent_mock.run = AsyncMock(return_value="scout reply")

    pool = MagicMock()
    pool.get_or_create = AsyncMock(return_value=agent_mock)

    feishu_client = MagicMock()
    feishu_client.send_text = AsyncMock()

    with (
        patch("hive.main.queries") as mock_q,
        patch("hive.main.load_group_config", return_value={}),
        patch("hive.main.build_scout_config", return_value=MagicMock()),
    ):
        mock_q.get_pending_inbox_messages = AsyncMock(return_value=rows)
        mock_q.mark_inbox_done = AsyncMock()
        mock_q.mark_inbox_failed = AsyncMock()

        await _recover_pending_messages(
            session_factory=session_factory,
            pool=pool,
            workspace=tmp_path,
            im_adapters={"feishu": feishu_client},
        )
        await asyncio.sleep(0)

    agent_mock.run.assert_awaited_once_with("hello scout", sender="Bob")
    feishu_client.send_text.assert_awaited_once_with("oc_group", "scout reply")
    mock_q.mark_inbox_done.assert_awaited_once()


@_requires_lark
@pytest.mark.asyncio
async def test_recover_no_pending_messages(tmp_path):
    """Empty pending list → no tasks, no agent calls."""
    session_factory = _make_session_factory([])
    pool = MagicMock()
    pool.get_or_create = AsyncMock()
    feishu_client = MagicMock()

    with patch("hive.main.queries") as mock_q:
        mock_q.get_pending_inbox_messages = AsyncMock(return_value=[])
        mock_q.mark_inbox_done = AsyncMock()

        await _recover_pending_messages(
            session_factory=session_factory,
            pool=pool,
            workspace=tmp_path,
            im_adapters={"feishu": feishu_client},
        )
        await asyncio.sleep(0)

    pool.get_or_create.assert_not_called()
    mock_q.mark_inbox_done.assert_not_called()


@_requires_lark
@pytest.mark.asyncio
async def test_recover_marks_failed_on_exception(tmp_path):
    """When agent.run() raises, mark_inbox_failed is called."""
    rows = [_make_keeper_row()]
    session_factory = _make_session_factory(rows)

    agent_mock = MagicMock()
    agent_mock.run = AsyncMock(side_effect=RuntimeError("crash"))

    pool = MagicMock()
    pool.get_or_create = AsyncMock(return_value=agent_mock)

    feishu_client = MagicMock()
    feishu_client.send_text = AsyncMock()

    with (
        patch("hive.main.queries") as mock_q,
        patch("hive.main.load_project_config", return_value={}),
        patch("hive.main.build_keeper_config", return_value=MagicMock()),
    ):
        mock_q.get_pending_inbox_messages = AsyncMock(return_value=rows)
        mock_q.mark_inbox_done = AsyncMock()
        mock_q.mark_inbox_failed = AsyncMock()

        await _recover_pending_messages(
            session_factory=session_factory,
            pool=pool,
            workspace=tmp_path,
            im_adapters={"feishu": feishu_client},
        )
        await asyncio.sleep(0)

    mock_q.mark_inbox_done.assert_not_called()
    mock_q.mark_inbox_failed.assert_awaited_once()
    error_arg = str(mock_q.mark_inbox_failed.call_args)
    assert "crash" in error_arg


@_requires_lark
@pytest.mark.asyncio
async def test_recover_telegram_message_uses_telegram_adapter(tmp_path):
    rows = [_make_scout_row(provider="telegram", source="telegram_group", message_source_id="7", chat_id="-100200")]
    session_factory = _make_session_factory(rows)

    agent_mock = MagicMock()
    agent_mock.run = AsyncMock(return_value="telegram reply")

    pool = MagicMock()
    pool.get_or_create = AsyncMock(return_value=agent_mock)

    telegram_client = MagicMock()
    telegram_client.send_text = AsyncMock()

    with (
        patch("hive.main.queries") as mock_q,
        patch("hive.main.load_group_config", return_value={}),
        patch("hive.main.build_scout_config", return_value=MagicMock()),
    ):
        mock_q.get_pending_inbox_messages = AsyncMock(return_value=rows)
        mock_q.mark_inbox_done = AsyncMock()
        mock_q.mark_inbox_failed = AsyncMock()

        await _recover_pending_messages(
            session_factory=session_factory,
            pool=pool,
            workspace=tmp_path,
            im_adapters={"telegram": telegram_client},
        )
        await asyncio.sleep(0)

    telegram_client.send_text.assert_awaited_once_with("-100200", "telegram reply")
    mock_q.mark_inbox_done.assert_awaited_once()


@_requires_lark
@pytest.mark.asyncio
async def test_recover_interrupted_agent_runs_marks_running_rows_failed():
    session = AsyncMock()
    session.__aenter__ = AsyncMock(return_value=session)
    session.__aexit__ = AsyncMock(return_value=None)
    session.commit = AsyncMock()
    session.add = MagicMock()

    running_row = MagicMock()
    running_row.id = "run_1"
    running_row.trace_id = "trace_1"
    running_row.project_id = "proj_1"
    running_row.agent_id = "keeper:proj_1"
    running_row.status = "running"
    running_row.error_message = None
    running_row.started_at = datetime(2026, 4, 20, 7, 0, 0)
    running_row.finished_at = None
    running_row.duration_ms = None

    session.execute = AsyncMock(
        side_effect=[
            _ExecuteResult(rows=[running_row]),
            _ExecuteResult(scalar_value=7),
        ]
    )
    session_factory = MagicMock(return_value=session)

    await _recover_interrupted_agent_runs(session_factory=session_factory)

    assert running_row.status == "failed"
    assert running_row.error_message == "Gateway restarted before the run completed. Please retry the request."
    assert running_row.finished_at is not None
    assert running_row.duration_ms is not None
    session.add.assert_called_once()
    event = session.add.call_args.args[0]
    assert event.run_id == "run_1"
    assert event.sequence_no == 8
    assert event.event_type == "run_recovered_as_failed"
    assert event.payload["reason"] == "gateway_restart_recovery"
    session.commit.assert_awaited_once()


@_requires_lark
@pytest.mark.asyncio
async def test_recover_interrupted_agent_runs_skips_when_none_running():
    session = AsyncMock()
    session.__aenter__ = AsyncMock(return_value=session)
    session.__aexit__ = AsyncMock(return_value=None)
    session.commit = AsyncMock()
    session.add = MagicMock()
    session.execute = AsyncMock(return_value=_ExecuteResult(rows=[]))
    session_factory = MagicMock(return_value=session)

    await _recover_interrupted_agent_runs(session_factory=session_factory)

    session.add.assert_not_called()
    session.commit.assert_not_awaited()


@_requires_lark
@pytest.mark.asyncio
async def test_recover_dingtalk_message_uses_cached_session_webhook(tmp_path: Path):
    rows = [
        _make_keeper_row(
            provider="dingtalk",
            source="dingtalk_private",
            message_source_id="dt_77",
            chat_id="cid_private_dt_1",
            sender_id="staff_alice",
            sender_name="Alice",
        )
    ]
    session_factory = _make_session_factory(rows)

    agent_mock = MagicMock()
    agent_mock.run = AsyncMock(return_value="dingtalk reply")

    pool = MagicMock()
    pool.get_or_create = AsyncMock(return_value=agent_mock)

    dingtalk_transport = AsyncMock()
    cache_path = tmp_path / "dingtalk-session-webhooks.json"
    dingtalk_adapter = DingTalkIMAdapter(
        dingtalk_transport,
        provider_app_id="ding_app_123",
        webhook_cache=DingTalkWebhookCache(storage_path=cache_path),
    )
    await dingtalk_adapter.parse_inbound(
        {
            "msgId": "dt_seed",
            "conversationType": "1",
            "conversationId": "cid_private_dt_1",
            "senderStaffId": "staff_alice",
            "senderNick": "Alice",
            "sessionWebhook": "https://example.com/private-webhook",
            "text": {"content": "seed"},
        }
    )

    with (
        patch("hive.main.queries") as mock_q,
        patch("hive.main.load_project_config", return_value={}),
        patch("hive.main.build_keeper_config", return_value=MagicMock()),
    ):
        mock_q.get_pending_inbox_messages = AsyncMock(return_value=rows)
        mock_q.mark_inbox_done = AsyncMock()
        mock_q.mark_inbox_failed = AsyncMock()

        await _recover_pending_messages(
            session_factory=session_factory,
            pool=pool,
            workspace=tmp_path,
            im_adapters={"dingtalk": dingtalk_adapter},
        )
        await asyncio.sleep(0)

    dingtalk_transport.send_text.assert_awaited_once_with("https://example.com/private-webhook", "dingtalk reply")
    mock_q.mark_inbox_done.assert_awaited_once()
