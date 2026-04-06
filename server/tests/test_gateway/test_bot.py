"""Tests for GatewayBot — rule matching, create flow, invite code handling."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from hive.gateway.bot import GatewayBot
from hive.gateway.project_service import slugify


def _make_bot(tmp_path):
    pool = MagicMock()
    auth = MagicMock()
    feishu = MagicMock()
    feishu.reply = AsyncMock()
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
        session_factory=session_factory,
        workspace=tmp_path / "projects",
    )
    return bot, feishu


def _msg(text: str, sender: str = "ou_alice", chat_id: str = "p2p_001"):
    msg = MagicMock()
    msg.text = text
    msg.sender_id = sender
    msg.chat_id = chat_id
    msg.sender_name = "Alice"
    return msg


@pytest.mark.asyncio
async def test_handle_creates_project_flow_on_create_keyword(tmp_path):
    bot, feishu = _make_bot(tmp_path)
    msg = _msg("create project")
    await bot.handle(msg)

    feishu.reply.assert_called_once()
    call_text = feishu.reply.call_args[0][1]
    # Flow now starts with template selection
    assert "template" in call_text.lower() or "custom" in call_text.lower()
    assert "ou_alice" in bot._sessions
    assert bot._sessions["ou_alice"]["step"] == "template"


@pytest.mark.asyncio
async def test_handle_create_flow_multi_step(tmp_path):
    bot, feishu = _make_bot(tmp_path)

    # Step 1: trigger create → template selection
    await bot.handle(_msg("create"))
    assert "ou_alice" in bot._sessions
    assert bot._sessions["ou_alice"]["step"] == "template"

    # Step 2: select custom template → go to name
    await bot.handle(_msg("custom"))
    assert bot._sessions["ou_alice"]["step"] == "name"
    assert bot._sessions["ou_alice"]["template_name"] is None

    # Step 3: provide project name
    await bot.handle(_msg("Xiaomi Auto Monitor"))
    assert bot._sessions["ou_alice"]["step"] == "keywords"
    assert bot._sessions["ou_alice"]["project_name"] == "Xiaomi Auto Monitor"

    # Step 4: provide keywords
    await bot.handle(_msg("Xiaomi SU7, Xiaomi Auto"))
    assert bot._sessions["ou_alice"]["step"] == "confirm"
    assert "Xiaomi SU7" in bot._sessions["ou_alice"]["keywords"]


@pytest.mark.asyncio
async def test_handle_create_flow_cancel(tmp_path):
    bot, feishu = _make_bot(tmp_path)
    bot._sessions["ou_alice"] = {"step": "confirm", "project_name": "Test", "keywords": []}

    await bot.handle(_msg("cancel"))
    assert "ou_alice" not in bot._sessions
    call_text = feishu.reply.call_args[0][1]
    assert "cancelled" in call_text.lower()


@pytest.mark.asyncio
async def test_handle_help(tmp_path):
    bot, feishu = _make_bot(tmp_path)
    await bot.handle(_msg("help"))

    call_text = feishu.reply.call_args[0][1]
    assert "dashboard" in call_text.lower()


@pytest.mark.asyncio
async def test_handle_default_fallback(tmp_path):
    bot, feishu = _make_bot(tmp_path)
    await bot.handle(_msg("random message"))

    feishu.reply.assert_called_once()


@pytest.mark.asyncio
async def test_try_handle_invite_code_success(tmp_path):
    bot, feishu = _make_bot(tmp_path)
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
    call_text = feishu.reply.call_args[0][1]
    assert "activate" in call_text.lower()
    assert "existing-account" in call_text.lower()


@pytest.mark.asyncio
async def test_try_handle_invite_code_invalid(tmp_path):
    bot, feishu = _make_bot(tmp_path)
    bot.auth.redeem_invite_code = AsyncMock(return_value=None)

    msg = _msg("invite code BADCODE")
    result = await bot.try_handle_invite_code(msg)

    assert result is True
    call_text = feishu.reply.call_args[0][1]
    assert "invalid" in call_text.lower()


@pytest.mark.asyncio
async def test_pending_user_cannot_start_create_flow(tmp_path):
    bot, feishu = _make_bot(tmp_path)
    bot._is_pending_activation = AsyncMock(return_value=True)

    await bot.handle(_msg("create project"))

    call_text = feishu.reply.call_args[0][1]
    assert "activating" in call_text.lower() or "activation" in call_text.lower()
    assert "existing-account" in call_text.lower()


@pytest.mark.asyncio
async def test_pending_user_help_mentions_existing_account_option(tmp_path):
    bot, feishu = _make_bot(tmp_path)
    bot._is_pending_activation = AsyncMock(return_value=True)

    await bot.handle(_msg("help"))

    call_text = feishu.reply.call_args[0][1]
    assert "existing-account" in call_text.lower()


@pytest.mark.asyncio
async def test_default_reply_mentions_binding_existing_account(tmp_path):
    bot, feishu = _make_bot(tmp_path)

    await bot.handle(_msg("hello there"))

    call_text = feishu.reply.call_args[0][1]
    assert "bind" in call_text.lower()
    assert "account" in call_text.lower()


@pytest.mark.asyncio
async def test_try_handle_invite_code_not_matched(tmp_path):
    bot, feishu = _make_bot(tmp_path)
    msg = _msg("hello world")
    result = await bot.try_handle_invite_code(msg)
    assert result is False
    feishu.reply.assert_not_called()


def test_slugify():
    assert slugify("小米汽车舆情监测") != ""
    assert len(slugify("a" * 100)) <= 64
    assert slugify("Test Project") == "test_project"
