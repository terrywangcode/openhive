"""Tests for Feishu WebSocket event dispatcher (feishu_ws.py)."""

import asyncio
import json
from unittest.mock import MagicMock

import pytest

# lark_oapi is an optional runtime dep not installed in the CI test environment.
# pytest.importorskip at module level causes the whole file to be skipped when
# the package is absent, which is the correct behaviour for these integration tests.
lark_oapi = pytest.importorskip("lark_oapi", reason="lark_oapi not installed")

from hive.gateway.feishu_ws import parse_sdk_event, schedule_on_loop  # noqa: E402


def _make_sdk_event(
    chat_id: str = "oc_group1",
    chat_type: str = "group",
    message_id: str = "om_001",
    content: str | None = None,
    sender_user_id: str = "ou_alice",
) -> MagicMock:
    """Build a mock P2ImMessageReceiveV1 matching the SDK's structure."""
    if content is None:
        content = json.dumps({"text": "Hello"})

    sender_id_obj = MagicMock()
    sender_id_obj.user_id = sender_user_id

    sender = MagicMock()
    sender.sender_id = sender_id_obj

    message = MagicMock()
    message.message_id = message_id
    message.chat_id = chat_id
    message.chat_type = chat_type
    message.content = content

    data = MagicMock()
    data.message = message
    data.sender = sender

    event = MagicMock()
    event.event = data
    return event


def test_parse_private_message():
    """Private (p2p) message is parsed correctly."""
    event = _make_sdk_event(chat_id="p2p_001", chat_type="p2p")
    msg = parse_sdk_event(event)
    assert msg is not None
    assert msg.is_private is True
    assert msg.chat_id == "p2p_001"
    assert msg.text == "Hello"
    assert msg.sender_id == "ou_alice"


def test_parse_group_message():
    """Group message is parsed correctly."""
    event = _make_sdk_event(chat_id="oc_group1", chat_type="group")
    msg = parse_sdk_event(event)
    assert msg is not None
    assert msg.is_private is False
    assert msg.chat_id == "oc_group1"


def test_parse_empty_text_returns_none():
    """Message with empty/whitespace text is rejected."""
    event = _make_sdk_event(content=json.dumps({"text": "   "}))
    assert parse_sdk_event(event) is None


def test_parse_no_text_key_returns_none():
    """Message with content missing 'text' key is rejected."""
    event = _make_sdk_event(content=json.dumps({"image_key": "img_xxx"}))
    assert parse_sdk_event(event) is None


def test_parse_invalid_json_content_returns_none():
    """Message with non-JSON content is rejected."""
    event = _make_sdk_event(content="not valid json")
    assert parse_sdk_event(event) is None


def test_parse_none_event_data_returns_none():
    """Event with None data is rejected."""
    event = MagicMock()
    event.event = None
    assert parse_sdk_event(event) is None


def test_parse_none_message_returns_none():
    """Event with None message is rejected."""
    event = MagicMock()
    data = MagicMock()
    data.message = None
    data.sender = MagicMock()
    event.event = data
    assert parse_sdk_event(event) is None


def test_parse_preserves_message_id():
    """Message ID is preserved in parsed output."""
    event = _make_sdk_event(message_id="om_unique_123")
    msg = parse_sdk_event(event)
    assert msg is not None
    assert msg.message_id == "om_unique_123"


def test_parse_strips_whitespace():
    """Leading/trailing whitespace in text is stripped."""
    event = _make_sdk_event(content=json.dumps({"text": "  hello world  "}))
    msg = parse_sdk_event(event)
    assert msg is not None
    assert msg.text == "hello world"


# ---------------------------------------------------------------------------
# schedule_on_loop — graceful degradation when loop is closed
# ---------------------------------------------------------------------------


async def _noop() -> None:
    pass


def test_schedule_on_loop_schedules_when_open():
    """schedule_on_loop submits coroutine when loop is running."""
    loop = asyncio.new_event_loop()
    try:
        future = schedule_on_loop(_noop(), loop)
        assert future is not None
        loop.run_until_complete(asyncio.wrap_future(future, loop=loop))
    finally:
        loop.close()


def test_schedule_on_loop_drops_silently_when_closed():
    """schedule_on_loop must not raise RuntimeError when loop is already closed."""
    loop = asyncio.new_event_loop()
    loop.close()
    # Should return None and log a warning, never raise
    result = schedule_on_loop(_noop(), loop)
    assert result is None
