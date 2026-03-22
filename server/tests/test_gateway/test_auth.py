"""Tests for AuthChecker — whitelist checks and invite code redemption."""

from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hive.gateway.auth import AuthChecker


def _session_factory(session_mock):
    """Return a factory that yields the given session mock as an async context manager."""
    @asynccontextmanager
    async def factory():
        yield session_mock
    return factory


@pytest.mark.asyncio
async def test_is_authorized_via_project():
    session = MagicMock()
    project = MagicMock()
    auth = AuthChecker(_session_factory(session))

    with patch("hive.gateway.auth.queries") as q:
        q.get_project_by_pm_user = AsyncMock(return_value=project)
        q.get_authorized_user = AsyncMock(return_value=None)
        result = await auth.is_authorized("ou_pm_user")

    assert result is True


@pytest.mark.asyncio
async def test_is_authorized_via_whitelist():
    session = MagicMock()
    auth_user = MagicMock()
    auth = AuthChecker(_session_factory(session))

    with patch("hive.gateway.auth.queries") as q:
        q.get_project_by_pm_user = AsyncMock(return_value=None)
        q.get_authorized_user = AsyncMock(return_value=auth_user)
        result = await auth.is_authorized("ou_pm_user")

    assert result is True


@pytest.mark.asyncio
async def test_is_not_authorized_unknown_user():
    session = MagicMock()
    auth = AuthChecker(_session_factory(session))

    with patch("hive.gateway.auth.queries") as q:
        q.get_project_by_pm_user = AsyncMock(return_value=None)
        q.get_authorized_user = AsyncMock(return_value=None)
        result = await auth.is_authorized("ou_unknown")

    assert result is False


@pytest.mark.asyncio
async def test_redeem_invite_code_success():
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    invite = MagicMock()
    invite.used_by = None
    invite.expires_at = now + timedelta(hours=1)
    invite.created_by = "ou_admin"

    session = MagicMock()
    session.add = MagicMock()
    session.commit = AsyncMock()

    auth = AuthChecker(_session_factory(session))

    with patch("hive.gateway.auth.queries") as q:
        q.get_invite_code = AsyncMock(return_value=invite)
        result = await auth.redeem_invite_code("ou_new_user", "CODE123")

    assert result is True
    assert invite.used_by == "ou_new_user"
    session.add.assert_called_once()
    session.commit.assert_called_once()


@pytest.mark.asyncio
async def test_redeem_invite_code_already_used():
    invite = MagicMock()
    invite.used_by = "ou_someone_else"

    session = MagicMock()
    auth = AuthChecker(_session_factory(session))

    with patch("hive.gateway.auth.queries") as q:
        q.get_invite_code = AsyncMock(return_value=invite)
        result = await auth.redeem_invite_code("ou_new_user", "CODE123")

    assert result is False


@pytest.mark.asyncio
async def test_redeem_invite_code_expired():
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    invite = MagicMock()
    invite.used_by = None
    invite.expires_at = now - timedelta(hours=1)

    session = MagicMock()
    auth = AuthChecker(_session_factory(session))

    with patch("hive.gateway.auth.queries") as q:
        q.get_invite_code = AsyncMock(return_value=invite)
        result = await auth.redeem_invite_code("ou_new_user", "CODE123")

    assert result is False


@pytest.mark.asyncio
async def test_redeem_invite_code_not_found():
    session = MagicMock()
    auth = AuthChecker(_session_factory(session))

    with patch("hive.gateway.auth.queries") as q:
        q.get_invite_code = AsyncMock(return_value=None)
        result = await auth.redeem_invite_code("ou_new_user", "INVALID")

    assert result is False
