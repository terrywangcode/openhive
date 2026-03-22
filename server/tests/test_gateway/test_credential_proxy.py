"""Tests for CredentialProxy — token issuance and permission enforcement."""

import os

import pytest

from hive.errors import AuthorizationError
from hive.gateway.credential_proxy import CredentialProxy


@pytest.fixture
def proxy():
    return CredentialProxy()


@pytest.mark.asyncio
async def test_issue_token_requires_registration(proxy):
    with pytest.raises(AuthorizationError, match="not registered"):
        await proxy.issue_token("unregistered_agent")


@pytest.mark.asyncio
async def test_token_is_consumed_on_use(proxy, monkeypatch):
    monkeypatch.setenv("MY_API_KEY", "secret_value")
    proxy.register_agent("keeper:test", {"MY_API_KEY"})

    token = await proxy.issue_token("keeper:test")
    result = await proxy.get_credential(token, "MY_API_KEY")
    assert result == "secret_value"

    # Token must be consumed
    with pytest.raises(AuthorizationError, match="Invalid or expired"):
        await proxy.get_credential(token, "MY_API_KEY")


@pytest.mark.asyncio
async def test_permission_denied_for_wrong_key(proxy, monkeypatch):
    monkeypatch.setenv("ALLOWED_KEY", "value")
    proxy.register_agent("scout:test", {"ALLOWED_KEY"})

    token = await proxy.issue_token("scout:test")
    with pytest.raises(AuthorizationError, match="not authorised"):
        await proxy.get_credential(token, "FORBIDDEN_KEY")


@pytest.mark.asyncio
async def test_wildcard_permission_allows_any_key(proxy, monkeypatch):
    monkeypatch.setenv("ANY_KEY", "any_value")
    proxy.register_agent("keeper:test", {"*"})

    token = await proxy.issue_token("keeper:test")
    result = await proxy.get_credential(token, "ANY_KEY")
    assert result == "any_value"


def test_unregister_removes_agent(proxy):
    proxy.register_agent("agent:x", {"KEY"})
    proxy.unregister_agent("agent:x")
    assert "agent:x" not in proxy._permissions


@pytest.mark.asyncio
async def test_unregistered_token_is_rejected(proxy):
    with pytest.raises(AuthorizationError):
        await proxy.get_credential("fake_token", "SOME_KEY")


def test_resolve_sync_resolves_env_var(proxy, monkeypatch):
    monkeypatch.setenv("DIRECT_KEY", "direct_value")
    result = proxy.resolve_sync("DIRECT_KEY")
    assert result == "direct_value"
