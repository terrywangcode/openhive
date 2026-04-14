"""Regression tests for CredentialProxy fail-close — issue #34.

Before the fix, LocalAgentPool.get_or_create() swallowed ConfigError with
`except Exception: pass`, silently creating agents without API keys.  This
meant a missing ANTHROPIC_API_KEY would be discovered only on the first LLM
call — with a confusing provider error instead of a clear config error.

After the fix:
  - Missing env var raises CredentialUnavailableError at agent creation time.
  - router._run_keeper and project_ws._handle_private catch it and send a
    readable error message to the user.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hive.agent.config import AgentConfig, LLMConfig, MemoryConfig
from hive.agent.scope import AgentScope


def _agent_config(agent_id: str = "keeper:proj_fc") -> AgentConfig:
    return AgentConfig(
        agent_id=agent_id,
        role="keeper",
        system_prompt="Test keeper",
        scope=AgentScope(project_id="proj_fc", agent_id=agent_id),
        memory_config=MemoryConfig(path="/tmp/MEMORY.md"),
        llm=LLMConfig(model="qwen3-max"),
        tools=[],
    )


# ---------------------------------------------------------------------------
# #34-a — CredentialUnavailableError must exist in hive.errors
# ---------------------------------------------------------------------------


def test_credential_unavailable_error_exists():
    """CredentialUnavailableError must be defined in hive.errors."""
    from hive.errors import CredentialUnavailableError, HiveError

    assert issubclass(CredentialUnavailableError, HiveError)


# ---------------------------------------------------------------------------
# #34-b — LocalAgentPool.get_or_create raises on missing API key
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_pool_raises_credential_unavailable_when_env_missing(tmp_path):
    """get_or_create raises CredentialUnavailableError when API key env var is absent."""
    from hive.errors import ConfigError, CredentialUnavailableError
    from hive.gateway.credential_proxy import CredentialProxy
    from hive.pool.local import LocalAgentPool

    proxy = CredentialProxy()
    pool = LocalAgentPool(credential_proxy=proxy)

    config = _agent_config()

    # Simulate resolve_sync raising ConfigError (env var missing)
    with patch.object(proxy, "resolve_sync", side_effect=ConfigError("Missing QWEN_API_KEY")):
        with pytest.raises(CredentialUnavailableError, match="QWEN_API_KEY"):
            await pool.get_or_create(config)


@pytest.mark.asyncio
async def test_pool_succeeds_when_credential_resolved(tmp_path):
    """get_or_create succeeds when resolve_sync returns a valid key."""
    from hive.gateway.credential_proxy import CredentialProxy
    from hive.pool.local import LocalAgentPool

    (tmp_path / "MEMORY.md").write_text("")
    proxy = CredentialProxy()
    pool = LocalAgentPool(credential_proxy=proxy)

    config = _agent_config()
    config.memory_config.path = str(tmp_path / "MEMORY.md")

    with (
        patch.object(proxy, "resolve_sync", return_value="sk-test-key"),
        patch.object(proxy, "register_agent"),
    ):
        agent = await pool.get_or_create(config)

    assert agent is not None
    assert agent.config.agent_id == config.agent_id


# ---------------------------------------------------------------------------
# #34-c — router and project_ws surface the error to the user
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_router_keeper_sends_user_message_on_credential_error():
    """_run_keeper catches CredentialUnavailableError and sends a user-readable message."""
    from hive.errors import CredentialUnavailableError
    from hive.gateway.feishu import FeishuMessage

    mock_pool = MagicMock()
    mock_pool.get_or_create = AsyncMock(side_effect=CredentialUnavailableError("Missing QWEN_API_KEY"))
    mock_feishu = AsyncMock()

    @asynccontextmanager
    async def fake_session():
        yield AsyncMock()

    from hive.db.models import Project

    mock_project = MagicMock(spec=Project)
    mock_project.id = "proj_fc"
    mock_binding = MagicMock()
    mock_binding.feishu_user_id = "ou_pm1"
    mock_binding.provider = "feishu"
    mock_binding.external_user_id = "ou_pm1"

    msg = MagicMock(spec=FeishuMessage)
    msg.chat_id = "p2p_chat"
    msg.text = "hello"
    msg.sender_name = "PM"
    msg.sender_id = "ou_pm1"
    msg.message_id = "msg_fc"
    msg.is_private = True

    with (
        patch(
            "hive.gateway.router.queries.list_project_pm_bindings_for_external_identity",
            AsyncMock(return_value=[(mock_project, mock_binding)]),
        ),
        patch("hive.gateway.router.load_project_config", return_value={}),
        patch("hive.gateway.router.build_keeper_config", return_value=MagicMock()),
    ):
        from hive.gateway.router import _route_private

        mock_auth = AsyncMock()
        mock_auth.is_authorized = AsyncMock(return_value=True)
        mock_bot = AsyncMock()

        await _route_private(
            msg=msg,
            pool=mock_pool,
            gateway_bot=mock_bot,
            auth=mock_auth,
            feishu=mock_feishu,
            session_factory=fake_session,
            workspace=None,
        )

    # send_text must have been called with an error message
    mock_feishu.send_text.assert_awaited()
    call_args = mock_feishu.send_text.call_args
    message_sent = call_args[0][1] if call_args else ""
    assert any(word in message_sent.lower() for word in ("unavailable", "credential", "config", "key", "error")), (
        f"Expected credential error message, got: {message_sent!r}"
    )
