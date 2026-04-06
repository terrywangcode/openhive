"""Tests for GatewayBot template selection step — reproduces #50."""

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import yaml


def _make_msg(sender_id: str = "ou_pm1", text: str = "", chat_id: str = "pm_chat"):
    msg = MagicMock()
    msg.sender_id = sender_id
    msg.text = text
    msg.chat_id = chat_id
    msg.message_id = "msg_001"
    return msg


def _make_bot(tmp_path: Path, templates_dir: Path | None = None):
    """Construct a minimal GatewayBot with mocked dependencies."""
    from hive.gateway.bot import GatewayBot

    feishu = AsyncMock()
    feishu.reply = AsyncMock()
    pool = AsyncMock()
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

    if templates_dir is None:
        templates_dir = tmp_path / "templates"
        templates_dir.mkdir(exist_ok=True)
        (templates_dir / "sentiment-monitoring.yaml").write_text(
            yaml.dump({
                "template": {
                    "name": "Sentiment Monitoring",
                    "description": "Brand sentiment pipeline",
                    "default_skills": ["intent-classifier-hybrid"],
                }
            }),
            encoding="utf-8",
        )

    bot = GatewayBot(
        feishu=feishu,
        pool=pool,
        session_factory=session_factory,
        workspace=tmp_path,
        templates_root=templates_dir,
    )
    return bot, feishu


# ---------------------------------------------------------------------------
# Template selection step
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_bot_create_project_sends_template_list(tmp_path):
    """After 'create project' intent, bot lists available templates."""
    bot, feishu = _make_bot(tmp_path)
    msg = _make_msg(text="create project")

    with patch.object(bot, "_detect_intent", return_value="create_project"):
        await bot.handle_message(msg)

    reply_text = feishu.reply.call_args[0][1]
    assert "Sentiment Monitoring" in reply_text or "sentiment" in reply_text.lower()
    assert "Custom" in reply_text or "custom" in reply_text.lower()


@pytest.mark.asyncio
async def test_bot_template_selection_stores_template_name(tmp_path):
    """PM selects '1' → session stores the template name."""
    bot, feishu = _make_bot(tmp_path)
    sender_id = "ou_pm1"

    # Seed the session as if template step is active
    bot._sessions[sender_id] = {"step": "template"}
    msg = _make_msg(sender_id=sender_id, text="1")

    await bot.handle_message(msg)

    session = bot._sessions.get(sender_id, {})
    assert session.get("template_name") == "sentiment-monitoring"
    assert session.get("step") == "name"  # moved to next step


@pytest.mark.asyncio
async def test_bot_custom_selection_stores_none(tmp_path):
    """PM selects 'custom' → session stores template_name=None."""
    bot, feishu = _make_bot(tmp_path)
    sender_id = "ou_pm2"
    bot._sessions[sender_id] = {"step": "template"}
    msg = _make_msg(sender_id=sender_id, text="custom")

    await bot.handle_message(msg)

    session = bot._sessions.get(sender_id, {})
    assert session.get("template_name") is None
    assert session.get("step") == "name"


@pytest.mark.asyncio
async def test_bot_invalid_template_selection_reprompts(tmp_path):
    """PM enters invalid option → bot re-prompts the template list."""
    bot, feishu = _make_bot(tmp_path)
    sender_id = "ou_pm3"
    bot._sessions[sender_id] = {"step": "template"}
    msg = _make_msg(sender_id=sender_id, text="99")

    await bot.handle_message(msg)

    # Should still be on template step
    assert bot._sessions[sender_id]["step"] == "template"
    feishu.reply.assert_called_once()
