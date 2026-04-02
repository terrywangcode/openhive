"""Tests for S1/S2/S3 message sensitivity classifier — issue #29.

S1 (safe)       → message passes through unchanged
S2 (PII)        → message is sanitized before reaching the LLM
S3 (sensitive)  → message is rejected; PM is notified
"""

from __future__ import annotations

import pytest

# ---------------------------------------------------------------------------
# #29-a — MessageClassifier.classify()
# ---------------------------------------------------------------------------


def test_normal_message_is_s1():
    """Ordinary business text classifies as S1 (safe)."""
    from hive.security.message_classifier import MessageClassifier

    clf = MessageClassifier()
    level, sanitized = clf.classify("今天用户反馈了 5 条负面评论，主要集中在刹车异响")
    assert level == "S1"
    assert sanitized == "今天用户反馈了 5 条负面评论，主要集中在刹车异响"


def test_api_key_pattern_is_s3():
    """Message containing API-key patterns classifies as S3 (blocked)."""
    from hive.security.message_classifier import MessageClassifier

    clf = MessageClassifier()
    for secret in (
        "sk-proj-abcdefgh1234567890",
        "sk-ant-api03-xxxxxxxxxxxxxxxx",
        "AKIAIOSFODNN7EXAMPLE",          # AWS access key
        "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ1c2VyMSJ9.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV",  # JWT (3 parts)
    ):
        level, sanitized = clf.classify(f"请用这个密钥连接: {secret}")
        assert level == "S3", f"Expected S3 for {secret!r}, got {level}"
        assert sanitized == "", f"S3 sanitized must be empty string, got {sanitized!r}"


def test_db_connection_string_is_s3():
    """DB connection strings classify as S3."""
    from hive.security.message_classifier import MessageClassifier

    clf = MessageClassifier()
    level, _ = clf.classify("连接地址是 postgresql://user:password@db.internal:5432/prod")
    assert level == "S3"


def test_pem_header_is_s3():
    """PEM certificate headers classify as S3."""
    from hive.security.message_classifier import MessageClassifier

    clf = MessageClassifier()
    level, _ = clf.classify("-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA")
    assert level == "S3"


def test_phone_number_is_s2():
    """Message containing phone number classifies as S2 (sanitized)."""
    from hive.security.message_classifier import MessageClassifier

    clf = MessageClassifier()
    level, sanitized = clf.classify("请联系 138-8888-8888 了解详情")
    assert level == "S2"
    assert "138-8888-8888" not in sanitized, "Phone number must be redacted"
    assert "REDACTED" in sanitized.upper() or "***" in sanitized, (
        f"Expected redaction marker in sanitized text, got: {sanitized!r}"
    )


def test_email_is_s2():
    """Message containing email address classifies as S2 (sanitized)."""
    from hive.security.message_classifier import MessageClassifier

    clf = MessageClassifier()
    level, sanitized = clf.classify("联系人 alice@example.com 会跟进")
    assert level == "S2"
    assert "alice@example.com" not in sanitized


def test_id_number_is_s2():
    """Chinese ID number (18 digits) classifies as S2."""
    from hive.security.message_classifier import MessageClassifier

    clf = MessageClassifier()
    level, sanitized = clf.classify("身份证号码 110101199001011234 需要核实")
    assert level == "S2"
    assert "110101199001011234" not in sanitized


def test_s3_takes_precedence_over_s2():
    """When both S2 (PII) and S3 (secret) patterns match, S3 wins."""
    from hive.security.message_classifier import MessageClassifier

    clf = MessageClassifier()
    level, _ = clf.classify(
        "联系 alice@example.com，密钥是 sk-proj-abc123456789"
    )
    assert level == "S3"


def test_s1_passthrough_preserves_text():
    """S1 sanitized output is identical to input."""
    from hive.security.message_classifier import MessageClassifier

    clf = MessageClassifier()
    text = "查询今日负面反馈数量"
    _, sanitized = clf.classify(text)
    assert sanitized == text


# ---------------------------------------------------------------------------
# #29-b/#29-c — Wire into router._route_group and project_ws._handle_group
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_route_group_drops_s3_message():
    """S3 message → router._route_group drops the message without calling Scout."""
    from pathlib import Path
    from unittest.mock import AsyncMock, MagicMock, patch

    from hive.db.models import Group
    from hive.gateway.feishu import FeishuMessage
    from hive.gateway.router import _route_group

    mock_group = MagicMock(spec=Group)
    mock_group.project_id = "proj_sec"
    mock_group.chat_id = "oc_sec"
    mock_group.id = "grp_sec"

    mock_pool = MagicMock()
    mock_pool.get_or_create = AsyncMock()
    mock_feishu = AsyncMock()

    mock_session = AsyncMock()
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=None)

    msg = MagicMock(spec=FeishuMessage)
    msg.is_private = False
    msg.chat_id = "oc_sec"
    msg.text = "密钥 sk-proj-secret1234567890abcdef"
    msg.sender_name = "User"
    msg.message_id = "msg_s3"

    with (
        patch("hive.gateway.router.queries.get_group_by_chat_and_app", AsyncMock(return_value=mock_group)),
        patch("hive.gateway.router.load_group_config", return_value={
            "scout": {"role": "test"}, "installed_skills": [],
        }),
        patch("hive.gateway.router.build_scout_config", return_value=MagicMock()),
    ):
        await _route_group(
            msg=msg,
            pool=mock_pool,
            feishu=mock_feishu,
            session_factory=MagicMock(return_value=mock_session),
            workspace=Path("/tmp"),
            app_id="app_001",
        )

    mock_pool.get_or_create.assert_not_awaited(), "Scout must NOT be created for S3 message"


@pytest.mark.asyncio
async def test_route_group_sanitizes_s2_message():
    """S2 message → Scout receives sanitized text, not the original with PII."""
    from pathlib import Path
    from unittest.mock import AsyncMock, MagicMock, patch

    from hive.db.models import Group
    from hive.gateway.feishu import FeishuMessage
    from hive.gateway.router import _route_group

    mock_group = MagicMock(spec=Group)
    mock_group.project_id = "proj_s2"
    mock_group.chat_id = "oc_s2"
    mock_group.id = "grp_s2"

    mock_scout = AsyncMock()
    mock_scout.run = AsyncMock(return_value=None)
    mock_scout.tools = None

    mock_pool = MagicMock()
    mock_pool.get_or_create = AsyncMock(return_value=mock_scout)
    mock_feishu = AsyncMock()

    mock_session = AsyncMock()
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=None)

    msg = MagicMock(spec=FeishuMessage)
    msg.is_private = False
    msg.chat_id = "oc_s2"
    msg.text = "联系 alice@example.com 了解详情"
    msg.sender_name = "User"
    msg.message_id = "msg_s2"
    msg.sender_id = "ou_s2_test"

    captured_text: list[str] = []

    async def _fake_run(text, sender):
        captured_text.append(text)
        return None

    mock_scout.run = _fake_run

    with (
        patch("hive.gateway.router.queries.get_group_by_chat_and_app", AsyncMock(return_value=mock_group)),
        patch("hive.gateway.router.queries.insert_inbox_message", AsyncMock(return_value=MagicMock(id=1))),
        patch("hive.gateway.router.queries.mark_inbox_done", AsyncMock()),
        patch("hive.gateway.router.queries.mark_inbox_failed", AsyncMock()),
        patch(
            "hive.gateway.router.queries.choose_conversation_session",
            AsyncMock(return_value=MagicMock(id="sess_1")),
        ),
        patch("hive.gateway.router.queries.append_conversation_message", AsyncMock()),
        patch("hive.gateway.router.load_group_config", return_value={
            "scout": {"role": "test"}, "installed_skills": [],
        }),
        patch("hive.gateway.router.build_scout_config", return_value=MagicMock()),
    ):
        await _route_group(
            msg=msg,
            pool=mock_pool,
            feishu=mock_feishu,
            session_factory=MagicMock(return_value=mock_session),
            workspace=Path("/tmp"),
            app_id="app_001",
        )

    # Give asyncio tasks a chance to run
    import asyncio
    await asyncio.sleep(0)

    if captured_text:
        assert "alice@example.com" not in captured_text[0], (
            "PII must be redacted before reaching Scout"
        )
