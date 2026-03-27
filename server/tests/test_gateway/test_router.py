"""Tests for Gateway router — authorisation checks and message routing."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hive.gateway.feishu import FeishuMessage
from hive.gateway.router import route_message


def _private_msg(sender_id: str = "ou_alice", text: str = "hello") -> FeishuMessage:
    return FeishuMessage(
        message_id="om_001",
        chat_id="p2p_alice",
        sender_id=sender_id,
        sender_name="Alice",
        text=text,
        is_private=True,
        raw={},
    )


def _group_msg(chat_id: str = "oc_group_001", text: str = "hi") -> FeishuMessage:
    return FeishuMessage(
        message_id="om_002",
        chat_id=chat_id,
        sender_id="ou_alice",
        sender_name="Alice",
        text=text,
        is_private=False,
        raw={},
    )


@pytest.fixture
def deps(tmp_path):
    pool = MagicMock()
    pool.get_or_create = AsyncMock(return_value=MagicMock(run=AsyncMock(return_value="ok")))
    gateway_bot = MagicMock()
    gateway_bot.handle = AsyncMock()
    gateway_bot.try_handle_invite_code = AsyncMock(return_value=False)
    auth = MagicMock()
    feishu = MagicMock()
    feishu.reply = AsyncMock()

    session = AsyncMock()
    session.__aenter__ = AsyncMock(return_value=session)
    session.__aexit__ = AsyncMock(return_value=None)
    session_factory = MagicMock(return_value=session)

    return {
        "pool": pool,
        "gateway_bot": gateway_bot,
        "auth": auth,
        "feishu": feishu,
        "session_factory": session_factory,
        "workspace": tmp_path,
    }


@pytest.mark.asyncio
async def test_unauthorized_user_gets_prompt(deps):
    deps["auth"].is_authorized = AsyncMock(return_value=False)
    msg = _private_msg()

    await route_message(msg, **deps)

    deps["feishu"].reply.assert_called_once()
    call_text = deps["feishu"].reply.call_args[0][1]
    assert "invite code" in call_text.lower()


@pytest.mark.asyncio
async def test_unauthorized_user_invite_code_handled(deps):
    deps["auth"].is_authorized = AsyncMock(return_value=False)
    deps["gateway_bot"].try_handle_invite_code = AsyncMock(return_value=True)
    msg = _private_msg(text="invite code ABC123")

    await route_message(msg, **deps)

    deps["feishu"].reply.assert_not_called()


@pytest.mark.asyncio
async def test_authorized_user_without_project_goes_to_gateway_bot(deps):
    deps["auth"].is_authorized = AsyncMock(return_value=True)

    with patch("hive.gateway.router.queries") as mock_queries:
        mock_queries.get_project_by_pm_user = AsyncMock(return_value=None)
        msg = _private_msg()
        await route_message(msg, **deps)

    deps["gateway_bot"].handle.assert_called_once_with(msg)


@pytest.mark.asyncio
async def test_group_message_to_unregistered_group_is_ignored(deps):
    with patch("hive.gateway.router.queries") as mock_queries:
        mock_queries.get_group_by_chat_id = AsyncMock(return_value=None)
        msg = _group_msg()
        await route_message(msg, **deps)

    deps["pool"].get_or_create.assert_not_called()
