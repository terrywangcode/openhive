"""Tests for GatewayBot — rule matching, navigation, and invite code handling."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from hive.channels import ProviderIdentity
from hive.gateway.bot import GatewayBot
from hive.gateway.project_service import slugify


def _make_bot(tmp_path):
    pool = MagicMock()
    auth = MagicMock()
    feishu = MagicMock()
    feishu.reply = AsyncMock()
    dingtalk = MagicMock()
    dingtalk.reply = AsyncMock()
    session_factory = MagicMock()
    session = AsyncMock()
    session.__aenter__.return_value = session
    session.__aexit__.return_value = None
    result = MagicMock()
    scalars = MagicMock()
    scalars.first.return_value = None
    result.scalars.return_value = scalars
    session.execute = AsyncMock(return_value=result)
    session_factory.return_value = session

    bot = GatewayBot(
        pool=pool,
        auth=auth,
        feishu=feishu,
        im_adapters={"feishu": feishu, "dingtalk": dingtalk},
        session_factory=session_factory,
    )
    return bot, feishu, dingtalk


def _msg(text: str, sender: str = "ou_alice", chat_id: str = "p2p_001"):
    msg = MagicMock()
    msg.text = text
    msg.sender_id = sender
    msg.chat_id = chat_id
    msg.sender_name = "Alice"
    msg.provider = "feishu"
    return msg


@pytest.mark.asyncio
async def test_handle_create_keyword_redirects_to_dashboard(tmp_path):
    bot, feishu, _ = _make_bot(tmp_path)
    await bot.handle(_msg("create project"))

    feishu.reply.assert_called_once()
    call_text = feishu.reply.call_args[0][1]
    assert "dashboard" in call_text.lower()
    assert "new project" in call_text.lower()
    assert "keeper" in call_text.lower()


@pytest.mark.asyncio
async def test_handle_help(tmp_path):
    bot, feishu, _ = _make_bot(tmp_path)
    await bot.handle(_msg("help"))

    call_text = feishu.reply.call_args[0][1]
    assert "dashboard" in call_text.lower()


@pytest.mark.asyncio
async def test_handle_default_fallback(tmp_path):
    bot, feishu, _ = _make_bot(tmp_path)
    await bot.handle(_msg("random message"))

    feishu.reply.assert_called_once()


@pytest.mark.asyncio
async def test_try_handle_invite_code_success(tmp_path):
    bot, feishu, _ = _make_bot(tmp_path)
    bot.auth.redeem_invite_code = AsyncMock(
        return_value=MagicMock(
            status="pending_activation",
            activation_url="http://localhost:3000/activate?token=abc",
            dashboard_url="http://localhost:3000/login",
        )
    )

    msg = _msg("invite code ABC123")
    result = await bot.try_handle_invite_code(msg)

    assert result is True
    provider_identity = bot.auth.redeem_invite_code.await_args.args[0]
    assert provider_identity == ProviderIdentity(provider="feishu", actor_id="ou_alice")
    call_text = feishu.reply.call_args[0][1]
    assert "activate" in call_text.lower()
    assert "existing-account" in call_text.lower()


@pytest.mark.asyncio
async def test_try_handle_invite_code_invalid(tmp_path):
    bot, feishu, _ = _make_bot(tmp_path)
    bot.auth.redeem_invite_code = AsyncMock(return_value=None)

    msg = _msg("invite code BADCODE")
    result = await bot.try_handle_invite_code(msg)

    assert result is True
    call_text = feishu.reply.call_args[0][1]
    assert "invalid" in call_text.lower()


@pytest.mark.asyncio
async def test_pending_user_cannot_start_create_flow(tmp_path):
    bot, feishu, _ = _make_bot(tmp_path)
    bot._is_pending_activation = AsyncMock(return_value=True)

    await bot.handle(_msg("create project"))

    call_text = feishu.reply.call_args[0][1]
    assert "activating" in call_text.lower() or "activation" in call_text.lower()
    assert "existing-account" in call_text.lower()


@pytest.mark.asyncio
async def test_pending_user_help_mentions_existing_account_option(tmp_path):
    bot, feishu, _ = _make_bot(tmp_path)
    bot._is_pending_activation = AsyncMock(return_value=True)

    await bot.handle(_msg("help"))

    call_text = feishu.reply.call_args[0][1]
    assert "existing-account" in call_text.lower()


@pytest.mark.asyncio
async def test_default_reply_mentions_binding_existing_account(tmp_path):
    bot, feishu, _ = _make_bot(tmp_path)

    await bot.handle(_msg("hello there"))

    call_text = feishu.reply.call_args[0][1]
    assert "bind" in call_text.lower()
    assert "account" in call_text.lower()


@pytest.mark.asyncio
async def test_try_handle_invite_code_not_matched(tmp_path):
    bot, feishu, _ = _make_bot(tmp_path)
    msg = _msg("hello world")
    result = await bot.try_handle_invite_code(msg)
    assert result is False
    feishu.reply.assert_not_called()


@pytest.mark.asyncio
async def test_try_handle_invite_code_uses_provider_specific_adapter(tmp_path):
    bot, feishu, dingtalk = _make_bot(tmp_path)
    bot.auth.redeem_invite_code = AsyncMock(
        return_value=MagicMock(
            status="pending_activation",
            activation_url="http://localhost:3000/activate?token=abc",
            dashboard_url="http://localhost:3000/login",
        )
    )

    msg = _msg("invite code DT123", sender="staff_alice", chat_id="cid_private_dt_1")
    msg.provider = "dingtalk"
    result = await bot.try_handle_invite_code(msg)

    assert result is True
    feishu.reply.assert_not_called()
    dingtalk.reply.assert_awaited_once()


def test_slugify():
    assert slugify("小米汽车舆情监测") != ""
    assert len(slugify("a" * 100)) <= 64
    assert slugify("Test Project") == "test_project"
