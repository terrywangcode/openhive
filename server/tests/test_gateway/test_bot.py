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
    msg = _msg("创建项目")
    await bot.handle(msg)

    feishu.reply.assert_called_once()
    call_text = feishu.reply.call_args[0][1]
    assert "项目名称" in call_text
    assert "ou_alice" in bot._sessions


@pytest.mark.asyncio
async def test_handle_create_flow_multi_step(tmp_path):
    bot, feishu = _make_bot(tmp_path)

    # Step 1: trigger create
    await bot.handle(_msg("创建"))
    assert "ou_alice" in bot._sessions

    # Step 2: provide project name
    await bot.handle(_msg("小米汽车舆情"))
    assert bot._sessions["ou_alice"]["step"] == "keywords"
    assert bot._sessions["ou_alice"]["project_name"] == "小米汽车舆情"

    # Step 3: provide keywords
    await bot.handle(_msg("小米SU7, 小米汽车"))
    assert bot._sessions["ou_alice"]["step"] == "confirm"
    assert "小米SU7" in bot._sessions["ou_alice"]["keywords"]


@pytest.mark.asyncio
async def test_handle_create_flow_cancel(tmp_path):
    bot, feishu = _make_bot(tmp_path)
    bot._sessions["ou_alice"] = {"step": "confirm", "project_name": "Test", "keywords": []}

    await bot.handle(_msg("取消"))
    assert "ou_alice" not in bot._sessions
    call_text = feishu.reply.call_args[0][1]
    assert "取消" in call_text


@pytest.mark.asyncio
async def test_handle_help(tmp_path):
    bot, feishu = _make_bot(tmp_path)
    await bot.handle(_msg("帮助"))

    call_text = feishu.reply.call_args[0][1]
    assert "创建项目" in call_text


@pytest.mark.asyncio
async def test_handle_default_fallback(tmp_path):
    bot, feishu = _make_bot(tmp_path)
    await bot.handle(_msg("random message"))

    feishu.reply.assert_called_once()


@pytest.mark.asyncio
async def test_try_handle_invite_code_success(tmp_path):
    bot, feishu = _make_bot(tmp_path)
    bot.auth.redeem_invite_code = AsyncMock(return_value=True)

    msg = _msg("邀请码 ABC123")
    result = await bot.try_handle_invite_code(msg)

    assert result is True
    call_text = feishu.reply.call_args[0][1]
    assert "验证成功" in call_text


@pytest.mark.asyncio
async def test_try_handle_invite_code_invalid(tmp_path):
    bot, feishu = _make_bot(tmp_path)
    bot.auth.redeem_invite_code = AsyncMock(return_value=False)

    msg = _msg("邀请码 BADCODE")
    result = await bot.try_handle_invite_code(msg)

    assert result is True
    call_text = feishu.reply.call_args[0][1]
    assert "无效" in call_text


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
