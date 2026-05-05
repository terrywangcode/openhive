"""Tests for Gateway router — authorisation checks and message routing."""

import asyncio
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hive.channels import ConversationKind, InboundMessage
from hive.connectors.source import FIXTURE_SOURCE_CONNECTOR_ID
from hive.gateway.feishu import FeishuMessage
from hive.gateway.router import _record_deterministic_group_signal, route_message


def _private_msg(sender_id: str = "ou_alice", text: str = "hello") -> FeishuMessage:
    return FeishuMessage(
        message_id="om_001",
        chat_id="p2p_alice",
        sender_id=sender_id,
        sender_name="Alice",
        text=text,
        is_private=True,
        raw={},
    )


def _group_msg(chat_id: str = "oc_group_001", text: str = "hi") -> FeishuMessage:
    return FeishuMessage(
        message_id="om_002",
        chat_id=chat_id,
        sender_id="ou_alice",
        sender_name="Alice",
        text=text,
        is_private=False,
        raw={},
    )


@pytest.fixture
def deps(tmp_path):
    pool = MagicMock()
    pool.get_or_create = AsyncMock(return_value=MagicMock(run=AsyncMock(return_value="ok")))
    gateway_bot = MagicMock()
    gateway_bot.handle = AsyncMock()
    gateway_bot.try_handle_invite_code = AsyncMock(return_value=False)
    auth = MagicMock()
    feishu = MagicMock()
    feishu.reply = AsyncMock()
    feishu.send_text = AsyncMock()
    feishu.add_reaction = AsyncMock(return_value="reaction_1")
    feishu.remove_reaction = AsyncMock()

    session = AsyncMock()
    session.__aenter__ = AsyncMock(return_value=session)
    session.__aexit__ = AsyncMock(return_value=None)
    session_factory = MagicMock(return_value=session)

    return {
        "pool": pool,
        "gateway_bot": gateway_bot,
        "auth": auth,
        "feishu": feishu,
        "session_factory": session_factory,
        "workspace": tmp_path,
    }


def _project_row(pm_user_id: str = "ou_alice") -> MagicMock:
    """Minimal project DB row for routing tests."""
    p = MagicMock()
    p.id = "proj_test"
    p.pm_user_id = pm_user_id
    return p


def _group_row(chat_id: str = "oc_group_001") -> MagicMock:
    """Minimal group DB row for routing tests."""
    g = MagicMock()
    g.id = "grp_uuid_001"
    g.chat_id = chat_id
    g.project_id = "proj_test"
    g.channel_id = "ch_001"
    g.feishu_app_id = None
    g.im_platform = "feishu"
    return g


def _project_binding_row(feishu_user_id: str = "ou_alice") -> MagicMock:
    binding = MagicMock()
    binding.feishu_user_id = feishu_user_id
    binding.provider = "feishu"
    binding.external_user_id = feishu_user_id
    return binding


def _conversation_row() -> MagicMock:
    row = MagicMock()
    row.id = "sess_1"
    row.project_id = "proj_test"
    row.agent_id = "keeper:proj_test"
    row.agent_role = "keeper"
    row.source = "feishu_private"
    row.counterparty_id = "ou_alice"
    row.counterparty_name = "Alice"
    row.group_id = None
    row.status = "active"
    row.message_count = 1
    row.started_at = None
    row.last_message_at = None
    row.last_trace_id = ""
    return row


class _DeterministicIngestDB:
    def __init__(self, project_id: str = "proj_test") -> None:
        self.scope = SimpleNamespace(project_id=project_id)
        self.rows: dict[str, list[dict[str, Any]]] = {
            "source_bindings": [],
            "normalized_source_events": [],
            "signal_queue": [],
        }
        self.next_ids = {"normalized_source_events": 100, "signal_queue": 200}

    async def query(self, table: str, **filters: object) -> list[dict[str, Any]]:
        return [
            row
            for row in self.rows[table]
            if row.get("project_id") == self.scope.project_id
            and all(row.get(key) == value for key, value in filters.items())
        ]

    async def insert(self, table: str, **data: object) -> dict[str, Any]:
        row = {"project_id": self.scope.project_id, **data}
        if table in self.next_ids:
            row["id"] = self.next_ids[table]
            self.next_ids[table] += 1
        self.rows[table].append(row)
        return row

    async def get_by_id(self, table: str, row_id: object) -> dict[str, Any] | None:
        for row in self.rows[table]:
            if row.get("project_id") == self.scope.project_id and row.get("id") == row_id:
                return row
        return None


def _stub_transcript_queries(mock_queries) -> None:
    conversation = _conversation_row()
    mock_queries.choose_conversation_session = AsyncMock(return_value=conversation)
    mock_queries.append_conversation_message = AsyncMock()
    mock_queries.get_conversation_session = AsyncMock(return_value=conversation)


async def _flush_background_tasks() -> None:
    for _ in range(3):
        await asyncio.sleep(0)


@pytest.mark.asyncio
async def test_unauthorized_user_gets_prompt(deps):
    deps["auth"].is_authorized = AsyncMock(return_value=False)
    msg = _private_msg()

    await route_message(msg, **deps)

    deps["feishu"].reply.assert_called_once()
    call_text = deps["feishu"].reply.call_args[0][1]
    assert "invite code" in call_text.lower()


@pytest.mark.asyncio
async def test_unauthorized_user_invite_code_handled(deps):
    deps["auth"].is_authorized = AsyncMock(return_value=False)
    deps["gateway_bot"].try_handle_invite_code = AsyncMock(return_value=True)
    msg = _private_msg(text="invite code ABC123")

    await route_message(msg, **deps)

    deps["feishu"].reply.assert_not_called()


@pytest.mark.asyncio
async def test_authorized_user_without_project_goes_to_gateway_bot(deps):
    deps["auth"].is_authorized = AsyncMock(return_value=True)

    with patch("hive.gateway.router.queries") as mock_queries:
        mock_queries.list_project_pm_bindings_for_external_identity = AsyncMock(return_value=[])
        msg = _private_msg()
        await route_message(msg, **deps)

    deps["auth"].is_authorized.assert_awaited_once()
    provider_identity = deps["auth"].is_authorized.await_args.args[0]
    assert provider_identity.provider == "feishu"
    assert provider_identity.actor_id == "ou_alice"
    deps["gateway_bot"].handle.assert_called_once()
    routed_msg = deps["gateway_bot"].handle.call_args.args[0]
    assert isinstance(routed_msg, InboundMessage)
    assert routed_msg.conversation_id == msg.chat_id


@pytest.mark.asyncio
async def test_private_route_uses_provider_aware_pm_binding_lookup(deps):
    deps["auth"].is_authorized = AsyncMock(return_value=True)

    with patch("hive.gateway.router.queries") as mock_queries:
        mock_queries.list_project_pm_bindings_for_external_identity = AsyncMock(return_value=[])
        msg = _private_msg(sender_id="ou_pm_bob")
        await route_message(msg, **deps)

    mock_queries.list_project_pm_bindings_for_external_identity.assert_awaited_once_with(
        deps["session_factory"].return_value.__aenter__.return_value,
        provider="feishu",
        external_user_id="ou_pm_bob",
    )


@pytest.mark.asyncio
async def test_gateway_bot_route_adds_and_removes_typing_reaction(deps):
    deps["auth"].is_authorized = AsyncMock(return_value=True)

    with patch("hive.gateway.router.queries") as mock_queries:
        mock_queries.list_project_pm_bindings_for_external_identity = AsyncMock(return_value=[])
        msg = _private_msg()
        await route_message(msg, **deps)

    deps["feishu"].add_reaction.assert_awaited_once_with(msg.message_id)
    deps["feishu"].remove_reaction.assert_awaited_once_with(msg.message_id, "reaction_1")


@pytest.mark.asyncio
async def test_route_message_accepts_normalized_inbound_message(deps):
    deps["auth"].is_authorized = AsyncMock(return_value=True)
    msg = InboundMessage(
        provider="feishu",
        conversation_kind=ConversationKind.DIRECT,
        conversation_id="p2p_alice",
        message_id="om_norm_1",
        sender_id="ou_alice",
        sender_display_name="Alice",
        text="hello",
    )

    with patch("hive.gateway.router.queries") as mock_queries:
        mock_queries.list_project_pm_bindings_for_external_identity = AsyncMock(return_value=[])
        await route_message(msg, **deps)

    deps["gateway_bot"].handle.assert_called_once_with(msg)


@pytest.mark.asyncio
async def test_authorized_user_with_multiple_projects_must_use_dedicated_keeper_bot(deps):
    deps["auth"].is_authorized = AsyncMock(return_value=True)

    proj_a = _project_row()
    proj_a.id = "proj_a"
    proj_b = _project_row()
    proj_b.id = "proj_b"

    with patch("hive.gateway.router.queries") as mock_queries:
        mock_queries.list_project_pm_bindings_for_external_identity = AsyncMock(
            return_value=[
                (proj_a, _project_binding_row()),
                (proj_b, _project_binding_row()),
            ]
        )
        msg = _private_msg()
        await route_message(msg, **deps)

    deps["feishu"].reply.assert_awaited_once()
    deps["gateway_bot"].handle.assert_not_called()


@pytest.mark.asyncio
async def test_group_message_to_unregistered_group_is_ignored(deps):
    with patch("hive.gateway.router.queries") as mock_queries:
        mock_queries.get_group_by_chat_id = AsyncMock(return_value=None)
        msg = _group_msg()
        await route_message(msg, **deps)

    deps["pool"].get_or_create.assert_not_called()


@pytest.mark.asyncio
async def test_telegram_private_message_routes_to_gateway_bot_via_provider_neutral_auth(deps):
    deps["auth"].is_authorized = AsyncMock(return_value=True)
    msg = InboundMessage(
        provider="telegram",
        conversation_kind=ConversationKind.DIRECT,
        conversation_id="12345",
        message_id="9",
        sender_id="99",
        sender_display_name="Alice",
        text="hello",
    )

    with patch("hive.gateway.router.queries") as mock_queries:
        mock_queries.list_project_pm_bindings_for_external_identity = AsyncMock(return_value=[])
        await route_message(msg, **deps)

    mock_queries.list_project_pm_bindings_for_external_identity.assert_awaited_once_with(
        deps["session_factory"].return_value.__aenter__.return_value,
        provider="telegram",
        external_user_id="99",
    )
    deps["gateway_bot"].handle.assert_called_once_with(msg)
    deps["pool"].get_or_create.assert_not_called()


@pytest.mark.asyncio
async def test_telegram_private_message_routes_to_keeper_after_provider_neutral_binding(deps):
    deps["auth"].is_authorized = AsyncMock(return_value=True)
    agent_mock = MagicMock()
    agent_mock.run = AsyncMock(return_value="telegram keeper reply")
    agent_mock.tools = None
    deps["pool"].get_or_create = AsyncMock(return_value=agent_mock)
    msg = InboundMessage(
        provider="telegram",
        conversation_kind=ConversationKind.DIRECT,
        conversation_id="12345",
        message_id="tg_private_1",
        sender_id="99",
        sender_display_name="Alice",
        text="hello from telegram dm",
    )

    with (
        patch("hive.gateway.router.queries") as mock_queries,
        patch("hive.gateway.router.load_project_config", return_value={}),
        patch("hive.gateway.router.build_keeper_config", return_value=MagicMock()),
    ):
        binding = _project_binding_row()
        binding.provider = "telegram"
        binding.external_user_id = "99"
        binding.feishu_user_id = None
        mock_queries.list_project_pm_bindings_for_external_identity = AsyncMock(
            return_value=[(_project_row(), binding)]
        )
        mock_queries.insert_inbox_message = AsyncMock(return_value=MagicMock(id=1))
        mock_queries.mark_inbox_done = AsyncMock()
        mock_queries.mark_inbox_failed = AsyncMock()
        _stub_transcript_queries(mock_queries)

        await route_message(msg, **deps)
        await _flush_background_tasks()

    deps["feishu"].reply.assert_awaited_once_with(msg, "telegram keeper reply")


@pytest.mark.asyncio
async def test_dingtalk_private_message_uses_provider_aware_binding_lookup(deps):
    deps["auth"].is_authorized = AsyncMock(return_value=True)
    msg = InboundMessage(
        provider="dingtalk",
        conversation_kind=ConversationKind.DIRECT,
        conversation_id="cid_private_dt_1",
        message_id="dt_1",
        sender_id="staff_alice",
        sender_display_name="Alice",
        text="hello",
        raw_payload={"session_webhook": "https://example.com/private-webhook"},
    )

    with patch("hive.gateway.router.queries") as mock_queries:
        mock_queries.list_project_pm_bindings_for_external_identity = AsyncMock(return_value=[])
        await route_message(msg, **deps)

    mock_queries.list_project_pm_bindings_for_external_identity.assert_awaited_once_with(
        deps["session_factory"].return_value.__aenter__.return_value,
        provider="dingtalk",
        external_user_id="staff_alice",
    )
    deps["gateway_bot"].handle.assert_called_once_with(msg)


@pytest.mark.asyncio
async def test_group_message_drops_when_binding_app_id_does_not_match(deps):
    with patch("hive.gateway.router.queries") as mock_queries:
        group = _group_row()
        group.feishu_app_id = "app_expected"
        mock_queries.get_group_by_chat_and_app = AsyncMock(return_value=group)
        msg = _group_msg()
        await route_message(msg, app_id="app_actual", **deps)

    deps["pool"].get_or_create.assert_not_called()


@pytest.mark.asyncio
async def test_deterministic_group_signal_uses_enabled_source_binding(deps):
    db = _DeterministicIngestDB()
    db.rows["source_bindings"].append(
        {
            "id": "source_binding_1",
            "project_id": "proj_test",
            "connector_id": "feishu.group_message.source",
            "source_type": "group_message",
            "external_ref": {"chat_id": "oc_group_001"},
            "display_name": "Customer group",
            "pack_ids": ["customer_signal_triage"],
            "entity_hint_config": {},
            "enabled": True,
        }
    )

    with patch("hive.db.scoped.ScopedDB", return_value=db):
        await _record_deterministic_group_signal(
            msg=InboundMessage(
                provider="feishu",
                conversation_kind=ConversationKind.GROUP,
                conversation_id="oc_group_001",
                message_id="om_binding_1",
                sender_id="ou_alice",
                sender_display_name="Alice",
                text="Need help before renewal.",
            ),
            group_row=_group_row(),
            session_factory=deps["session_factory"],
        )

    assert len(db.rows["signal_queue"]) == 1
    assert len(db.rows["normalized_source_events"]) == 1
    signal = db.rows["signal_queue"][0]
    event = db.rows["normalized_source_events"][0]
    assert signal["extra"]["source_binding_id"] == "source_binding_1"
    assert signal["extra"]["pack_ids"] == ["customer_signal_triage"]
    assert event["source_binding_id"] == "source_binding_1"


@pytest.mark.asyncio
async def test_deterministic_group_signal_uses_provider_neutral_fixture_source(deps):
    db = _DeterministicIngestDB()
    db.rows["source_bindings"].append(
        {
            "id": "fixture_source_binding_1",
            "project_id": "proj_test",
            "connector_id": FIXTURE_SOURCE_CONNECTOR_ID,
            "source_type": "group_message",
            "external_ref": {"conversation_id": "fixture_room_001"},
            "display_name": "Fixture group",
            "pack_ids": ["market_intelligence"],
            "entity_hint_config": {},
            "enabled": True,
        }
    )

    with patch("hive.db.scoped.ScopedDB", return_value=db):
        await _record_deterministic_group_signal(
            msg=InboundMessage(
                provider="fixture",
                conversation_kind=ConversationKind.GROUP,
                conversation_id="fixture_room_001",
                message_id="fixture_msg_1",
                sender_id="fixture_user",
                sender_display_name="Fixture User",
                text="Competitor launch signal.",
            ),
            group_row=_group_row(chat_id="fixture_room_001"),
            session_factory=deps["session_factory"],
        )

    assert len(db.rows["signal_queue"]) == 1
    assert len(db.rows["normalized_source_events"]) == 1
    assert db.rows["signal_queue"][0]["extra"]["source_connector_id"] == FIXTURE_SOURCE_CONNECTOR_ID
    assert db.rows["signal_queue"][0]["extra"]["source_binding_id"] == "fixture_source_binding_1"
    assert db.rows["normalized_source_events"][0]["provider"] == "fixture"


@pytest.mark.asyncio
async def test_telegram_group_routes_with_provider_specific_source(deps):
    scout = MagicMock()
    scout.run = AsyncMock(return_value="ok")
    scout.tools = None
    deps["pool"].get_or_create = AsyncMock(return_value=scout)

    group = _group_row(chat_id="-100200")
    group.im_platform = "telegram"
    group.feishu_app_id = None
    conversation = _conversation_row()

    msg = InboundMessage(
        provider="telegram",
        conversation_kind=ConversationKind.GROUP,
        conversation_id="-100200",
        message_id="tg_1",
        sender_id="99",
        sender_display_name="Alice",
        text="hello",
    )

    with (
        patch("hive.gateway.router.queries") as mock_queries,
        patch("hive.gateway.router.load_group_config", return_value={}),
        patch("hive.gateway.router.load_project_config", return_value={}),
        patch(
            "hive.gateway.router.build_scout_config",
            return_value=MagicMock(agent_id="scout:proj_test:grp_uuid_001"),
        ),
    ):
        mock_queries.get_group_by_chat_and_provider = AsyncMock(return_value=group)
        mock_queries.insert_inbox_message = AsyncMock(return_value=MagicMock(id=1))
        mock_queries.choose_conversation_session = AsyncMock(return_value=conversation)
        mock_queries.append_conversation_message = AsyncMock()
        mock_queries.get_conversation_session = AsyncMock(return_value=conversation)
        mock_queries.bind_trace_llm_usage_to_session = AsyncMock()
        mock_queries.mark_inbox_done = AsyncMock()
        mock_queries.mark_inbox_failed = AsyncMock()

        await route_message(msg, **deps)
        await _flush_background_tasks()

    deps["feishu"].reply.assert_awaited_once_with(msg, "ok")
    assert mock_queries.choose_conversation_session.await_args.kwargs["source"] == "telegram_group"


# ---------------------------------------------------------------------------
# Regression: Keeper must reply even when agent.run() returns empty string
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_keeper_sends_fallback_when_reply_is_empty(deps):
    """_run_keeper must send a fallback message when agent.run() returns ''."""
    agent_mock = MagicMock()
    agent_mock.run = AsyncMock(return_value="")  # LLM returned empty text
    agent_mock.tools = None
    deps["pool"].get_or_create = AsyncMock(return_value=agent_mock)
    deps["auth"].is_authorized = AsyncMock(return_value=True)

    with (
        patch("hive.gateway.router.queries") as mock_queries,
        patch("hive.gateway.router.load_project_config", return_value={}),
        patch("hive.gateway.router.build_keeper_config", return_value=MagicMock()),
    ):
        mock_queries.list_project_pm_bindings_for_external_identity = AsyncMock(
            return_value=[(_project_row(), _project_binding_row())]
        )
        mock_queries.insert_inbox_message = AsyncMock(return_value=MagicMock(id=1))
        mock_queries.mark_inbox_done = AsyncMock()
        mock_queries.mark_inbox_failed = AsyncMock()
        _stub_transcript_queries(mock_queries)
        msg = _private_msg(text="run pwd and show me the results")
        await route_message(msg, **deps)
        await asyncio.sleep(0)  # flush the background task

    deps["feishu"].reply.assert_awaited_once()
    sent_text = deps["feishu"].reply.await_args.args[1]
    assert len(sent_text) > 0, "fallback message must not be empty"


@pytest.mark.asyncio
async def test_keeper_sends_reply_when_agent_returns_text(deps):
    """_run_keeper sends the agent's text response when non-empty."""
    agent_mock = MagicMock()
    agent_mock.run = AsyncMock(return_value="I cannot run shell commands.")
    agent_mock.tools = None
    deps["pool"].get_or_create = AsyncMock(return_value=agent_mock)
    deps["auth"].is_authorized = AsyncMock(return_value=True)

    with (
        patch("hive.gateway.router.queries") as mock_queries,
        patch("hive.gateway.router.load_project_config", return_value={}),
        patch("hive.gateway.router.build_keeper_config", return_value=MagicMock()),
    ):
        mock_queries.list_project_pm_bindings_for_external_identity = AsyncMock(
            return_value=[(_project_row(), _project_binding_row())]
        )
        mock_queries.insert_inbox_message = AsyncMock(return_value=MagicMock(id=1))
        mock_queries.mark_inbox_done = AsyncMock()
        mock_queries.mark_inbox_failed = AsyncMock()
        _stub_transcript_queries(mock_queries)
        msg = _private_msg(text="run pwd and show me the results")
        await route_message(msg, **deps)
        await _flush_background_tasks()

    deps["feishu"].reply.assert_awaited_once()
    sent_text = deps["feishu"].reply.await_args.args[1]
    assert sent_text == "I cannot run shell commands."
    deps["feishu"].add_reaction.assert_awaited_once_with(msg.message_id)
    deps["feishu"].remove_reaction.assert_awaited_once_with(msg.message_id, "reaction_1")


# ---------------------------------------------------------------------------
# Regression: Scout must not send duplicate message when send_message was used
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_scout_no_fallback_when_send_message_tool_fired(deps):
    """When Scout calls send_message and returns '', the fallback must NOT fire."""
    from hive.agent.tools.scout_tools import SendMessageTool, send_message_fired

    send_msg_tool = MagicMock(spec=SendMessageTool)

    tools_mock = MagicMock()
    tools_mock._tools = {"send_message": send_msg_tool}

    agent_mock = MagicMock()

    async def _run_and_set_flag(*args, **kwargs):
        # Simulate Scout calling send_message during the run
        send_message_fired.set(True)
        return ""  # LLM returned empty text after using the tool

    agent_mock.run = AsyncMock(side_effect=_run_and_set_flag)
    agent_mock.tools = tools_mock
    deps["pool"].get_or_create = AsyncMock(return_value=agent_mock)

    with (
        patch("hive.gateway.router.queries") as mock_queries,
        patch("hive.gateway.router.load_group_config", return_value={}),
        patch("hive.gateway.router.build_scout_config", return_value=MagicMock()),
    ):
        mock_queries.get_group_by_chat_id = AsyncMock(return_value=_group_row())
        mock_queries.get_group_by_chat_and_app = AsyncMock(return_value=_group_row())
        mock_queries.insert_inbox_message = AsyncMock(return_value=MagicMock(id=1))
        mock_queries.mark_inbox_done = AsyncMock()
        mock_queries.mark_inbox_failed = AsyncMock()
        _stub_transcript_queries(mock_queries)
        msg = _group_msg(text="run pwd and show me the results")
        await route_message(msg, **deps)
        await _flush_background_tasks()

    # reply should NOT be called by the router (Scout already replied via tool)
    deps["feishu"].reply.assert_not_called()
    deps["feishu"].add_reaction.assert_awaited_once_with(msg.message_id)
    deps["feishu"].remove_reaction.assert_awaited_once_with(msg.message_id, "reaction_1")


@pytest.mark.asyncio
async def test_scout_sends_fallback_when_no_reply_and_no_tool(deps):
    """Scout sends fallback when agent returns '' and send_message was never called."""
    from hive.agent.tools.scout_tools import SendMessageTool

    send_msg_tool = MagicMock(spec=SendMessageTool)

    tools_mock = MagicMock()
    tools_mock._tools = {"send_message": send_msg_tool}

    agent_mock = MagicMock()
    agent_mock.run = AsyncMock(return_value="")
    agent_mock.tools = tools_mock
    deps["pool"].get_or_create = AsyncMock(return_value=agent_mock)

    # Use a distinct message_id to avoid the deduplication cache from the previous test
    msg = FeishuMessage(
        message_id="om_fallback_unique",
        chat_id="oc_group_002",
        sender_id="ou_alice",
        sender_name="Alice",
        text="run pwd and show me the results",
        is_private=False,
        raw={},
    )

    with (
        patch("hive.gateway.router.queries") as mock_queries,
        patch("hive.gateway.router.load_group_config", return_value={}),
        patch("hive.gateway.router.build_scout_config", return_value=MagicMock()),
    ):
        mock_queries.get_group_by_chat_id = AsyncMock(return_value=_group_row(chat_id="oc_group_002"))
        mock_queries.get_group_by_chat_and_app = AsyncMock(return_value=_group_row(chat_id="oc_group_002"))
        mock_queries.insert_inbox_message = AsyncMock(return_value=MagicMock(id=1))
        mock_queries.mark_inbox_done = AsyncMock()
        mock_queries.mark_inbox_failed = AsyncMock()
        _stub_transcript_queries(mock_queries)
        await route_message(msg, **deps)
        await asyncio.sleep(0)

    deps["feishu"].reply.assert_awaited_once()
    sent_text = deps["feishu"].reply.await_args.args[1]
    assert "sorry" in sent_text.lower() or "couldn't" in sent_text.lower()


@pytest.mark.asyncio
async def test_scout_suppresses_final_reply_when_send_message_tool_already_sent(deps):
    """When Scout already sent a reply via tool, router must not send the final text too."""
    from hive.agent.tools.scout_tools import SendMessageTool, send_message_fired

    send_msg_tool = MagicMock(spec=SendMessageTool)

    tools_mock = MagicMock()
    tools_mock._tools = {"send_message": send_msg_tool}

    agent_mock = MagicMock()

    async def _run_and_return_text(*args, **kwargs):
        send_message_fired.set(True)
        return "I am doing well! How can I assist you today?"

    agent_mock.run = AsyncMock(side_effect=_run_and_return_text)
    agent_mock.tools = tools_mock
    deps["pool"].get_or_create = AsyncMock(return_value=agent_mock)

    with (
        patch("hive.gateway.router.queries") as mock_queries,
        patch("hive.gateway.router.load_group_config", return_value={}),
        patch("hive.gateway.router.build_scout_config", return_value=MagicMock()),
    ):
        mock_queries.get_group_by_chat_id = AsyncMock(return_value=_group_row(chat_id="oc_group_003"))
        mock_queries.get_group_by_chat_and_app = AsyncMock(return_value=_group_row(chat_id="oc_group_003"))
        mock_queries.insert_inbox_message = AsyncMock(return_value=MagicMock(id=1))
        mock_queries.mark_inbox_done = AsyncMock()
        mock_queries.mark_inbox_failed = AsyncMock()
        _stub_transcript_queries(mock_queries)
        msg = _group_msg(chat_id="oc_group_003", text="how is going?")
        msg.message_id = "om_tool_then_text"
        await route_message(msg, **deps)
        await asyncio.sleep(0)

    deps["feishu"].reply.assert_not_called()
