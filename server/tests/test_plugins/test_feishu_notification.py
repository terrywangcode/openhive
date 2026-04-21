"""Tests for FeishuNotificationPlugin."""

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock

import pytest

from hive.plugins.notification.feishu import FeishuNotificationPlugin


def _make_plugin(pm_user_id: str | None = "alice", feishu_user_id: str | None = "ou_alice"):
    feishu = MagicMock()
    feishu.send_text = AsyncMock()

    project_mock = MagicMock()
    project_mock.pm_user_id = pm_user_id
    project_mock.id = "proj_x"

    session_mock = MagicMock()

    @asynccontextmanager
    async def session_factory():
        yield session_mock

    # Two-step lookup: first execute returns project, second returns project binding row
    project_result = MagicMock()
    project_result.scalars.return_value.first.return_value = project_mock

    binding_result = MagicMock()
    if feishu_user_id:
        binding_mock = MagicMock()
        binding_mock.feishu_user_id = feishu_user_id
        binding_result.scalars.return_value.first.return_value = binding_mock
    else:
        binding_result.scalars.return_value.first.return_value = None

    session_mock.execute = AsyncMock(side_effect=[project_result, binding_result])

    plugin = FeishuNotificationPlugin(feishu_client=feishu, session_factory=session_factory)
    return plugin, feishu, project_mock


@pytest.mark.asyncio
async def test_notify_pm_sends_text():
    plugin, feishu, _ = _make_plugin(pm_user_id="alice", feishu_user_id="ou_alice")
    result = await plugin.notify_pm("proj_x", "Pipeline alert!")

    feishu.send_text.assert_called_once_with("ou_alice", "Pipeline alert!")
    assert result == "ou_alice"


@pytest.mark.asyncio
async def test_notify_pm_returns_empty_when_project_not_found():
    plugin, feishu, project_mock = _make_plugin()
    # Simulate project not in DB
    from contextlib import asynccontextmanager

    session_mock = MagicMock()
    result_mock = MagicMock()
    result_mock.scalars.return_value.first.return_value = None
    from unittest.mock import AsyncMock
    session_mock.execute = AsyncMock(return_value=result_mock)

    @asynccontextmanager
    async def empty_factory():
        yield session_mock

    plugin._session_factory = empty_factory
    result = await plugin.notify_pm("missing_proj", "hello")
    assert result == ""
    feishu.send_text.assert_not_called()


@pytest.mark.asyncio
async def test_notify_pm_returns_empty_when_no_pm_user_id():
    plugin, feishu, _ = _make_plugin(pm_user_id=None, feishu_user_id=None)
    result = await plugin.notify_pm("proj_x", "hello")
    assert result == ""
    feishu.send_text.assert_not_called()


@pytest.mark.asyncio
async def test_notify_pm_returns_empty_on_send_failure():
    plugin, feishu, _ = _make_plugin(pm_user_id="alice", feishu_user_id="ou_alice")
    feishu.send_text = AsyncMock(side_effect=Exception("Feishu API error"))

    result = await plugin.notify_pm("proj_x", "message")
    assert result == ""


@pytest.mark.asyncio
async def test_send_to_group_calls_feishu():
    plugin, feishu, _ = _make_plugin()
    await plugin.send_to_group("oc_group_001", "Group message")
    feishu.send_text.assert_called_once_with("oc_group_001", "Group message")


@pytest.mark.asyncio
async def test_send_to_group_swallows_exception():
    plugin, feishu, _ = _make_plugin()
    feishu.send_text = AsyncMock(side_effect=Exception("network error"))

    # Should not raise
    await plugin.send_to_group("oc_group_001", "message")


# ---------------------------------------------------------------------------
# notify_pm_with_card — regression for "wire cards" sprint task
# ---------------------------------------------------------------------------


def _make_plugin_with_card():
    """Like _make_plugin but with send_card_message mocked."""
    feishu = MagicMock()
    feishu.send_text = AsyncMock()
    feishu.send_card_message = AsyncMock()

    project_mock = MagicMock()
    project_mock.pm_user_id = "alice"
    project_mock.id = "proj_x"

    session_mock = MagicMock()

    @asynccontextmanager
    async def session_factory():
        yield session_mock

    project_result = MagicMock()
    project_result.scalars.return_value.first.return_value = project_mock

    binding_result = MagicMock()
    binding_mock = MagicMock()
    binding_mock.feishu_user_id = "ou_alice"
    binding_result.scalars.return_value.first.return_value = binding_mock

    session_mock.execute = AsyncMock(side_effect=[project_result, binding_result])
    plugin = FeishuNotificationPlugin(feishu_client=feishu, session_factory=session_factory)
    return plugin, feishu


@pytest.mark.asyncio
async def test_notify_pm_with_card_sends_card_not_text():
    """notify_pm_with_card() uses send_card_message, not send_text.

    Regression: the NotificationPlugin lacked a card-sending method, so
    interactive cards built by gateway or plugin helpers had no delivery path.
    """
    plugin, feishu = _make_plugin_with_card()

    card = {"header": {"template": "red"}, "elements": []}
    result = await plugin.notify_pm_with_card("proj_x", card)

    feishu.send_card_message.assert_called_once_with("ou_alice", card)
    feishu.send_text.assert_not_called()
    assert result == "ou_alice"


@pytest.mark.asyncio
async def test_notify_pm_with_card_returns_empty_when_pm_not_found():
    """notify_pm_with_card returns empty string when PM Feishu ID is unknown."""
    plugin, feishu = _make_plugin_with_card()

    # Override session to return no PM
    session_mock = MagicMock()
    result_mock = MagicMock()
    result_mock.scalars.return_value.first.return_value = None
    session_mock.execute = AsyncMock(return_value=result_mock)

    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def empty_factory():
        yield session_mock

    plugin._session_factory = empty_factory
    result = await plugin.notify_pm_with_card("missing_proj", {})
    assert result == ""
    feishu.send_card_message.assert_not_called()
