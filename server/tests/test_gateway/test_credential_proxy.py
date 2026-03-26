"""Tests for CredentialProxy — token issuance and permission enforcement."""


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


# ---------------------------------------------------------------------------
# TTL tests  (Issue #7)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_expired_token_raises_auth_error(proxy, monkeypatch):
    """Token issued and then fetched after TTL expiry must raise AuthorizationError."""
    import hive.gateway.credential_proxy as cp_module

    monkeypatch.setenv("SOME_KEY", "value")
    proxy.register_agent("keeper:ttl_test", {"SOME_KEY"})

    # Issue token at t=0
    token = await proxy.issue_token("keeper:ttl_test")

    # Advance clock beyond TOKEN_TTL_SECONDS
    original_monotonic = cp_module.time.monotonic
    monkeypatch.setattr(
        cp_module.time, "monotonic",
        lambda: original_monotonic() + cp_module.TOKEN_TTL_SECONDS + 1,
    )

    with pytest.raises(AuthorizationError, match="expired"):
        await proxy.get_credential(token, "SOME_KEY")


@pytest.mark.asyncio
async def test_evict_expired_removes_stale_tokens(proxy, monkeypatch):
    """_evict_expired() removes tokens past their TTL from _tokens."""
    import hive.gateway.credential_proxy as cp_module

    proxy.register_agent("keeper:evict_test", {"*"})
    token = await proxy.issue_token("keeper:evict_test")

    assert token in proxy._tokens

    original_monotonic = cp_module.time.monotonic
    monkeypatch.setattr(
        cp_module.time, "monotonic",
        lambda: original_monotonic() + cp_module.TOKEN_TTL_SECONDS + 1,
    )

    proxy._evict_expired()
    assert token not in proxy._tokens


@pytest.mark.asyncio
async def test_token_still_valid_within_ttl(proxy, monkeypatch):
    """Token used just before TTL expiry must succeed."""
    monkeypatch.setenv("VALID_KEY", "ok")
    proxy.register_agent("keeper:valid", {"VALID_KEY"})
    token = await proxy.issue_token("keeper:valid")
    result = await proxy.get_credential(token, "VALID_KEY")
    assert result == "ok"


@pytest.mark.asyncio
async def test_issue_token_evicts_old_tokens(proxy, monkeypatch):
    """Calling issue_token() evicts any already-expired tokens."""
    import hive.gateway.credential_proxy as cp_module

    proxy.register_agent("keeper:evict2", {"*"})
    old_token = await proxy.issue_token("keeper:evict2")

    original_monotonic = cp_module.time.monotonic
    monkeypatch.setattr(
        cp_module.time, "monotonic",
        lambda: original_monotonic() + cp_module.TOKEN_TTL_SECONDS + 1,
    )

    # Issuing a new token should trigger eviction of the old one
    await proxy.issue_token("keeper:evict2")
    assert old_token not in proxy._tokens
