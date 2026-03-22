"""Tests for Feishu webhook signature verification and message parsing."""

import hashlib
import hmac
import json
import time

import pytest

from hive.errors import AuthorizationError
from hive.gateway.feishu import FeishuWebhook


@pytest.fixture
def webhook():
    return FeishuWebhook(
        verification_token="test_token",
        app_id="cli_test",
        app_secret="test_secret",
    )


def _make_valid_signature(secret: str, timestamp: str, nonce: str, body: bytes) -> str:
    return hmac.new(
        key=secret.encode(),
        msg=f"{timestamp}{nonce}".encode() + body,
        digestmod=hashlib.sha256,
    ).hexdigest()


def test_verify_signature_valid(webhook):
    ts = str(int(time.time()))
    nonce = "abc123"
    body = b'{"type": "event_callback"}'
    sig = _make_valid_signature("test_secret", ts, nonce, body)

    webhook.verify_signature(timestamp=ts, nonce=nonce, body=body, signature=sig)  # should not raise


def test_verify_signature_invalid(webhook):
    ts = str(int(time.time()))
    with pytest.raises(AuthorizationError):
        webhook.verify_signature(
            timestamp=ts, nonce="abc", body=b"body", signature="bad_sig"
        )


def test_verify_signature_stale_timestamp(webhook):
    old_ts = str(int(time.time()) - 600)  # 10 minutes ago
    with pytest.raises(AuthorizationError, match="expired"):
        webhook.verify_signature(
            timestamp=old_ts, nonce="x", body=b"x", signature="any"
        )


def test_verify_signature_bad_timestamp(webhook):
    with pytest.raises(AuthorizationError, match="timestamp"):
        webhook.verify_signature(
            timestamp="not_a_number", nonce="x", body=b"x", signature="any"
        )


def test_handle_challenge_returns_challenge(webhook):
    payload = {"type": "url_verification", "challenge": "abc123"}
    result = webhook.handle_challenge(payload)
    assert result == {"challenge": "abc123"}


def test_handle_challenge_returns_none_for_events(webhook):
    payload = {"type": "event_callback", "event": {}}
    result = webhook.handle_challenge(payload)
    assert result is None


def test_parse_message_private(webhook):
    payload = {
        "event": {
            "type": "message",
            "message": {
                "message_id": "om_001",
                "chat_id": "p2p_chat_001",
                "chat_type": "p2p",
                "content": json.dumps({"text": "Hello"}),
            },
            "sender": {
                "sender_id": {"user_id": "ou_alice"},
            },
        }
    }
    msg = webhook.parse_message(payload)
    assert msg is not None
    assert msg.is_private is True
    assert msg.text == "Hello"
    assert msg.sender_id == "ou_alice"


def test_parse_message_group(webhook):
    payload = {
        "event": {
            "type": "message",
            "message": {
                "message_id": "om_002",
                "chat_id": "oc_group_001",
                "chat_type": "group",
                "content": json.dumps({"text": "Group message"}),
            },
            "sender": {
                "sender_id": {"user_id": "ou_bob"},
            },
        }
    }
    msg = webhook.parse_message(payload)
    assert msg is not None
    assert msg.is_private is False
    assert msg.chat_id == "oc_group_001"


def test_parse_message_returns_none_for_non_message_event(webhook):
    payload = {"event": {"type": "im.message.reaction.created"}}
    result = webhook.parse_message(payload)
    assert result is None


def test_parse_message_returns_none_for_empty_text(webhook):
    payload = {
        "event": {
            "type": "message",
            "message": {
                "message_id": "om_003",
                "chat_id": "p2p_chat_001",
                "chat_type": "p2p",
                "content": json.dumps({"text": "   "}),
            },
            "sender": {"sender_id": {"user_id": "ou_alice"}},
        }
    }
    result = webhook.parse_message(payload)
    assert result is None
