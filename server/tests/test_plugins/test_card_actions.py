"""Tests for the neutral plugin card-action dispatcher."""

import pytest

from hive.plugins.notification.card_actions import dispatch_plugin_card_action


@pytest.mark.asyncio
async def test_dispatch_plugin_card_action_returns_false_without_registered_plugins():
    handled = await dispatch_plugin_card_action(
        action_value={"action": "mark_feedback_handled"},
        session_factory=object(),
    )

    assert handled is False
