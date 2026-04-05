"""Tests for the gateway IM adapter boundary."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from hive.gateway.feishu import FeishuIMAdapter, FeishuMessage


@pytest.mark.asyncio
async def test_feishu_im_adapter_delegates_message_operations() -> None:
    client = AsyncMock()
    client.add_reaction.return_value = "reaction_1"
    adapter = FeishuIMAdapter(client)
    message = FeishuMessage(
        message_id="om_1",
        chat_id="oc_1",
        sender_id="ou_1",
        sender_name="Alice",
        text="hello",
        is_private=True,
        raw={},
    )

    await adapter.reply(message, "hi")
    await adapter.send_text("oc_1", "reply")
    await adapter.send_card_message("oc_1", {"type": "card"})
    reaction_id = await adapter.add_reaction("om_1")
    await adapter.remove_reaction("om_1", "reaction_1")

    client.reply.assert_awaited_once_with(message, "hi")
    client.send_text.assert_awaited_once_with("oc_1", "reply")
    client.send_card_message.assert_awaited_once_with("oc_1", {"type": "card"})
    client.add_reaction.assert_awaited_once_with("om_1", "Typing")
    client.remove_reaction.assert_awaited_once_with("om_1", "reaction_1")
    assert reaction_id == "reaction_1"
