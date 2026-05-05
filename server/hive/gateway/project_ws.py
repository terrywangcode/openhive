"""Per-channel Feishu WebSocket manager.

Manages one WS long-connection per ProjectChannel that has Feishu App credentials
configured. Incoming messages are routed:
  - Private message → Keeper for the channel's project
  - Group message   → Scout identified by (chat_id, app_id)
"""

from __future__ import annotations

import asyncio
import time
from datetime import datetime
from typing import TYPE_CHECKING, Protocol, cast

import structlog
from sqlalchemy import select

from hive.agent.ai_settings import (
    llm_config_from_effective_settings,
    resolve_keeper_ai_settings,
    resolve_scout_ai_settings,
)
from hive.agent.config import build_keeper_config
from hive.agent.tools.scout_tools import send_message_fired
from hive.channels import ConversationKind, EndpointBinding, InboundMessage, ProviderIdentity
from hive.config import load_project_config
from hive.db import queries
from hive.db.models import ProjectChannel
from hive.errors import CredentialUnavailableError
from hive.gateway.deterministic_signals import record_deterministic_group_signal
from hive.gateway.feishu import FeishuIMAdapter
from hive.tracing import generate_trace_id, get_trace_id, set_trace_id

logger = structlog.get_logger("hive.gateway.project_ws")

# Deduplication: track recently processed message_ids to prevent duplicate handling
# when both global WS and project WS try to process the same message via fallback
_RECENTLY_PROCESSED: dict[str, float] = {}
_PROCESSED_TTL_SECONDS = 5.0

# Strong references to background agent tasks (same pattern as router.py)
_BACKGROUND_TASKS: set[asyncio.Task] = set()

if TYPE_CHECKING:
    from pathlib import Path

    import lark_oapi as lark
    from sqlalchemy.ext.asyncio import AsyncSession

    from hive.gateway.im_adapter import IMAdapter
    from hive.pool.base import AgentPool

logger = structlog.get_logger("hive.gateway.project_ws")


class _AsyncSessionContextManager(Protocol):
    async def __aenter__(self) -> AsyncSession:
        ...

    async def __aexit__(self, exc_type: object, exc: object, tb: object) -> bool | None:
        ...


class _SessionFactory(Protocol):
    def __call__(self) -> _AsyncSessionContextManager:
        ...


class _ProjectPmBindingRow(Protocol):
    username: str
    provider: str | None
    external_user_id: str | None
    feishu_user_id: str | None


class _KeeperPairingCodeRow(Protocol):
    username: str
    used_at: datetime | None
    expires_at: datetime


class _InboxRow(Protocol):
    id: int


class _ConversationSessionRow(Protocol):
    id: str


class _GroupRow(Protocol):
    id: str
    project_id: str
    chat_id: str
    name: str | None


class _SendMessageToolRow(Protocol):
    _im_adapter: object | None


class _ToolRegistryRow(Protocol):
    _tools: dict[str, _SendMessageToolRow]


def _as_project_pm_binding_row(row: object) -> _ProjectPmBindingRow:
    return cast(_ProjectPmBindingRow, row)


def _as_keeper_pairing_code_row(row: object) -> _KeeperPairingCodeRow:
    return cast(_KeeperPairingCodeRow, row)


def _as_inbox_row(row: object) -> _InboxRow:
    return cast(_InboxRow, row)


def _as_conversation_session_row(row: object) -> _ConversationSessionRow:
    return cast(_ConversationSessionRow, row)


def _as_group_row(row: object) -> _GroupRow:
    return cast(_GroupRow, row)


def _is_manual_session_reset(text: str) -> bool:
    """Return True when the message explicitly asks for a fresh session."""
    return text.strip() == "/new"


def _extract_pairing_code(text: str) -> str | None:
    """Extract a Keeper pairing code from a DM like ``pair ABC123``."""
    normalized = text.strip()
    if not normalized:
        return None
    upper = normalized.upper()
    for prefix in ("PAIR ", "BIND "):
        if upper.startswith(prefix):
            return normalized[len(prefix) :].strip().upper() or None
    return None


def _normalize_inbound(msg: InboundMessage, *, provider_app_id: str | None = None) -> InboundMessage:
    """Coerce project-WS inputs into one normalized provider-neutral message."""
    return InboundMessage.from_gateway_message(msg, provider_app_id=provider_app_id)


class ProjectWSManager:
    """Manages per-channel Feishu WebSocket connections."""

    def __init__(
        self,
        pool: AgentPool,
        session_factory,
        workspace: Path,
        loop: asyncio.AbstractEventLoop,
    ):
        self._pool = pool
        self._session_factory = session_factory
        self._workspace = workspace
        self._loop = loop
        self._clients: dict[str, lark.ws.Client] = {}  # keyed by channel_id

    def start_channel(
        self,
        channel_id: str,
        project_id: str,
        app_id: str,
        app_secret: str,
        is_keeper: bool = False,
    ) -> None:
        """Start (or restart) a WS listener for a channel.

        is_keeper controls whether private messages are routed to the Keeper agent.
        If False, private messages on this channel are silently ignored — the channel
        is used only for Scout group messages.
        """
        from hive.gateway.feishu_ws import build_event_handler, start_ws_client

        self.stop_channel(channel_id)

        pool = self._pool
        workspace = self._workspace
        loop = self._loop
        session_factory = self._session_factory

        feishu = FeishuIMAdapter.from_credentials(app_id=app_id, app_secret=app_secret)

        async def on_message(msg: InboundMessage) -> None:
            structlog.contextvars.clear_contextvars()
            set_trace_id(generate_trace_id())
            normalized_msg = _normalize_inbound(msg, provider_app_id=app_id)
            if normalized_msg.conversation_kind == ConversationKind.DIRECT:
                if not is_keeper:
                    # Scout-only channel — private messages are not supported.
                    # Scout only handles group messages. To talk to Keeper, use
                    # the dedicated Keeper channel.
                    logger.info(
                        "project_ws.private_ignored_non_keeper",
                        hint="Scout channels only handle group messages. Add the bot to a Feishu group to use Scout.",
                        channel_id=channel_id,
                        sender_id=normalized_msg.sender_id,
                    )
                    return
                await _handle_private(
                    msg=normalized_msg,
                    project_id=project_id,
                    pool=pool,
                    feishu=feishu,
                    workspace=workspace,
                    session_factory=session_factory,
                )
            else:
                await _handle_group(
                    msg=normalized_msg,
                    app_id=app_id,
                    pool=pool,
                    feishu=feishu,
                    session_factory=session_factory,
                    workspace=workspace,
                )

        async def on_card_action(action_value: dict, operator_id: str) -> None:
            pass  # Per-project card actions not wired yet

        handler = build_event_handler(
            encrypt_key="",
            verification_token="",
            on_message=on_message,
            on_card_action=on_card_action,
            loop=loop,
        )

        client = start_ws_client(app_id, app_secret, handler)
        if client is None:
            logger.warning(
                "project_ws.start_failed",
                channel_id=channel_id,
                project_id=project_id,
                app_id=app_id,
                reason="client_not_ready",
            )
            return

        self._clients[channel_id] = client
        logger.info(
            "project_ws.started",
            channel_id=channel_id,
            project_id=project_id,
            app_id=app_id,
            is_keeper=is_keeper,
        )

    # Keep legacy alias so existing callers (tests, old code paths) don't break immediately
    def start_project(self, project_id: str, app_id: str, app_secret: str) -> None:
        """Deprecated: use start_channel. Kept for backwards compatibility."""
        self.start_channel(
            channel_id=f"legacy:{project_id}",
            project_id=project_id,
            app_id=app_id,
            app_secret=app_secret,
        )

    def stop_channel(self, channel_id: str) -> None:
        """Stop the WS listener for a channel (if running)."""
        from hive.gateway.feishu_ws import stop_ws_client

        client = self._clients.pop(channel_id, None)
        if client is not None:
            stop_ws_client(client)
            logger.info("project_ws.stopped", channel_id=channel_id)

    def stop_project(self, project_id: str) -> None:
        """Deprecated: use stop_channel. Stops the legacy alias entry if present."""
        self.stop_channel(f"legacy:{project_id}")

    async def start_all_configured(self, encryption_key: str, global_app_id: str = "") -> None:
        """Scan DB and start WS for every ProjectChannel with credentials.

        Args:
            encryption_key: Key used to decrypt channel app_secrets.
            global_app_id: Platform-level app_id to exclude (handled by global WS).
        """
        from hive.gateway.crypto import decrypt_secret

        async with self._session_factory() as session:
            stmt = select(ProjectChannel).where(
                ProjectChannel.feishu_app_secret_enc.isnot(None),
            )
            if global_app_id:
                stmt = stmt.where(ProjectChannel.feishu_app_id != global_app_id)
            result = await session.execute(stmt)
            channels = result.scalars().all()

        for ch in channels:
            try:
                app_secret = decrypt_secret(ch.feishu_app_secret_enc, encryption_key)
                self.start_channel(ch.id, ch.project_id, ch.feishu_app_id, app_secret, is_keeper=ch.is_keeper)
            except Exception as exc:
                logger.warning(
                    "project_ws.start_failed",
                    channel_id=ch.id,
                    project_id=ch.project_id,
                    error=str(exc),
                )

    def stop_all(self) -> None:
        """Stop all WS clients (called on shutdown)."""
        for cid in list(self._clients):
            self.stop_channel(cid)


# ---------------------------------------------------------------------------
# Internal message handlers
# ---------------------------------------------------------------------------


async def _handle_private(
    msg: InboundMessage,
    project_id: str,
    pool: AgentPool,
    feishu: IMAdapter,
    workspace,
    session_factory: _SessionFactory | None = None,
) -> None:
    """Route a private message to the Keeper for the channel's project."""

    msg = _normalize_inbound(msg)
    provider_identity = ProviderIdentity.from_inbound(msg)

    if msg.provider != "feishu":
        logger.info("project_ws.private_provider_not_supported", provider=msg.provider, sender_id=msg.sender_id)
        await feishu.send_text(
            msg.chat_id,
            "Direct Keeper pairing is currently supported only on Feishu.",
        )
        return

    if session_factory is not None:
        async with session_factory() as _s:
            project, pm_binding = await queries.get_project_pm_binding(_s, project_id)

            if project is None or pm_binding is None:
                await feishu.send_text(
                    msg.chat_id,
                    "This Keeper bot is not fully configured yet. Please contact the administrator.",
                )
                return
            pm_binding_row = _as_project_pm_binding_row(pm_binding)

            keeper_binding = None
            bound_provider = pm_binding_row.provider or ("feishu" if pm_binding_row.feishu_user_id else None)
            bound_actor_id = pm_binding_row.external_user_id or pm_binding_row.feishu_user_id
            if bound_provider and bound_actor_id:
                keeper_binding = EndpointBinding.for_keeper(
                    project_id=project_id,
                    actor_id=bound_actor_id,
                    provider=bound_provider,
                    provider_app_id=provider_identity.provider_app_id,
                )

            if keeper_binding is not None:
                if not keeper_binding.matches_identity(provider_identity):
                    await feishu.send_text(
                        msg.chat_id,
                        "This Keeper bot is bound to a different PM account. "
                        "Please use your assigned project bot or contact the administrator.",
                    )
                    logger.warning(
                        "project_ws.private_sender_rejected",
                        project_id=project_id,
                        sender_id=msg.sender_id,
                        expected_actor_id=keeper_binding.actor_id,
                        expected_provider=keeper_binding.provider,
                    )
                    return
            else:
                pairing_code = _extract_pairing_code(msg.text)
                if pairing_code is None:
                    await feishu.send_text(
                        msg.chat_id,
                        "This Keeper bot is not paired yet. Generate a pairing code in the dashboard "
                        "and send `pair YOUR_CODE` here to bind your Feishu account.",
                    )
                    logger.info(
                        "project_ws.private_pairing_required",
                        project_id=project_id,
                        sender_id=msg.sender_id,
                    )
                    return

                code_row = await queries.get_keeper_pairing_code(
                    _s,
                    project_id=project_id,
                    code=pairing_code,
                )
                if code_row is None:
                    await feishu.send_text(
                        msg.chat_id,
                        "Invalid pairing code. Please generate a new code in the dashboard and try again.",
                    )
                    return
                code_row_view = _as_keeper_pairing_code_row(code_row)
                if code_row_view.username != pm_binding_row.username:
                    await feishu.send_text(
                        msg.chat_id,
                        "Invalid pairing code. Please generate a new code in the dashboard and try again.",
                    )
                    return
                if code_row_view.used_at is not None:
                    await feishu.send_text(
                        msg.chat_id,
                        "This pairing code has already been used. Generate a new one in the dashboard.",
                    )
                    return
                if code_row_view.expires_at < datetime.now().replace(tzinfo=None):
                    await feishu.send_text(
                        msg.chat_id,
                        "This pairing code has expired. Generate a new one in the dashboard.",
                    )
                    return

                paired_at = datetime.now().replace(tzinfo=None)
                await queries.bind_project_pm_external_identity(
                    _s,
                    project_id=project_id,
                    username=pm_binding_row.username,
                    provider=provider_identity.provider,
                    external_user_id=provider_identity.actor_id,
                )
                await queries.mark_keeper_pairing_code_used(
                    _s,
                    row=code_row,
                    provider=provider_identity.provider,
                    external_user_id=provider_identity.actor_id,
                    used_at=paired_at,
                )
                await _s.commit()
                await feishu.send_text(
                    msg.chat_id,
                    "Pairing successful. This Feishu account is now bound to the project Keeper bot. "
                    "Send your next message normally to talk to Keeper.",
                )
                logger.info(
                    "project_ws.private_paired",
                    project_id=project_id,
                    username=pm_binding_row.username,
                    provider=provider_identity.provider,
                    external_user_id=provider_identity.actor_id,
                )
                return

    if session_factory is None:
        logger.error("project_ws.private_missing_session_factory", project_id=project_id)
        await feishu.send_text(
            msg.chat_id,
            "Keeper is temporarily unavailable. Please contact the administrator.",
        )
        return

    project_config = load_project_config(project_id, workspace=workspace)
    async with session_factory() as _s:
        keeper_ai = await resolve_keeper_ai_settings(
            _s,
            project_id=project_id,
            project_config=project_config,
        )
    config = build_keeper_config(
        project_id,
        project_config,
        project_root=(workspace / project_id) if workspace is not None else None,
        llm=llm_config_from_effective_settings(keeper_ai),
        profile_name=keeper_ai.effective_profile,
        llm_source=keeper_ai.effective_source,
    )
    try:
        keeper = await pool.get_or_create(config)
    except CredentialUnavailableError as exc:
        logger.error("project_ws.keeper_credential_error", project_id=project_id, error=str(exc))
        await feishu.send_text(
            msg.chat_id,
            "Keeper is currently unavailable: the LLM API key is not configured. "
            "Please ask the platform administrator to check the server environment.",
        )
        return

    # WAL: persist before dispatch
    inbox_id: int | None = None
    conversation_id: str | None = None
    if session_factory is not None and msg.message_id:
        async with session_factory() as _s:
            _row = await queries.insert_inbox_message(
                _s,
                message_source_id=msg.message_id,
                provider=msg.provider,
                source=msg.conversation_source,
                chat_id=msg.chat_id,
                sender_id=msg.sender_id,
                sender_name=msg.sender_name,
                text=msg.text,
                is_private=True,
                role="keeper",
                project_id=project_id,
                group_id=None,
            )
        if _row is None:
            logger.debug("project_ws.private_dedup_by_inbox", message_id=msg.message_id)
            return
        inbox_id = _as_inbox_row(_row).id
    async with session_factory() as _s:
        conversation = await queries.choose_conversation_session(
            _s,
            project_id=project_id,
            agent_id=config.agent_id,
            agent_role="keeper",
            source=msg.conversation_source,
            counterparty_id=msg.sender_id,
            counterparty_name=msg.sender_name,
            group_id=None,
            manual_reset=_is_manual_session_reset(msg.text),
        )
        await queries.append_conversation_message(
            _s,
            conversation=conversation,
            project_id=project_id,
            agent_id=config.agent_id,
            trace_id=get_trace_id(),
            role="user",
            content_text=msg.text,
            sender_id=msg.sender_id,
            sender_name=msg.sender_name,
            message_source_id=msg.message_id,
        )
        await _s.commit()
        conversation_id = _as_conversation_session_row(conversation).id

    async def _run_and_reply() -> None:
        message_id = msg.message_id
        reaction_id = await feishu.add_reaction(message_id) if message_id is not None else None
        try:
            reply = await keeper.run(msg.text, sender=msg.sender_name, session_id=conversation_id)
            if conversation_id is not None:
                async with session_factory() as _s:
                    await queries.bind_trace_llm_usage_to_session(
                        _s,
                        project_id=project_id,
                        trace_id=get_trace_id(),
                        session_id=conversation_id,
                    )
            if reply:
                await feishu.send_text(msg.chat_id, reply)
                if conversation_id is not None:
                    async with session_factory() as _s:
                        conversation = await queries.get_conversation_session(
                            _s, project_id=project_id, session_id=conversation_id
                        )
                        if conversation is not None:
                            await queries.append_conversation_message(
                                _s,
                                conversation=conversation,
                                project_id=project_id,
                                agent_id=config.agent_id,
                                trace_id=get_trace_id(),
                                role="assistant",
                                content_text=reply,
                                sender_id=None,
                                sender_name="Keeper",
                                message_source_id=None,
                            )
                            await _s.commit()
            if inbox_id is not None:
                async with session_factory() as _s:
                    await queries.mark_inbox_done(_s, inbox_id)
        except Exception as exc:
            logger.error("project_ws.keeper_error", project_id=project_id, error=str(exc))
            if conversation_id is not None:
                async with session_factory() as _s:
                    await queries.bind_trace_llm_usage_to_session(
                        _s,
                        project_id=project_id,
                        trace_id=get_trace_id(),
                        session_id=conversation_id,
                    )
            if inbox_id is not None:
                async with session_factory() as _s:
                    await queries.mark_inbox_failed(_s, inbox_id, f"{type(exc).__name__}: {exc}")
            try:
                error_text = (
                    f"Keeper encountered an error: {type(exc).__name__}. "
                    "Please check the server logs or contact the admin."
                )
                await feishu.send_text(
                    msg.chat_id,
                    error_text,
                )
                if conversation_id is not None:
                    async with session_factory() as _s:
                        conversation = await queries.get_conversation_session(
                            _s, project_id=project_id, session_id=conversation_id
                        )
                        if conversation is not None:
                            await queries.append_conversation_message(
                                _s,
                                conversation=conversation,
                                project_id=project_id,
                                agent_id=config.agent_id,
                                trace_id=get_trace_id(),
                                role="assistant",
                                content_text=error_text,
                                sender_id=None,
                                sender_name="Keeper",
                                message_source_id=None,
                            )
                            await _s.commit()
            except Exception:
                pass
        finally:
            if reaction_id and message_id is not None:
                await feishu.remove_reaction(message_id, reaction_id)

    task = asyncio.create_task(_run_and_reply())
    _BACKGROUND_TASKS.add(task)
    task.add_done_callback(_BACKGROUND_TASKS.discard)


async def _handle_group(
    msg: InboundMessage,
    app_id: str,
    pool: AgentPool,
    feishu: IMAdapter,
    session_factory: _SessionFactory,
    workspace,
) -> None:
    """Route a group message to the Scout identified by (chat_id, app_id).

    Adds a typing reaction while the Scout is thinking, sends the reply back
    to the group, and injects the active IM adapter into the send_message tool
    so the Scout can also proactively call send_message.

    Deduplication: prevent duplicate handling when both global WS and project
    WS find the same group via fallback. Only the first handler proceeds.
    """
    msg = _normalize_inbound(msg, provider_app_id=app_id or None)
    # Deduplication: skip if this message was recently processed
    # Use message_id if available, otherwise fall back to text hash
    now = time.monotonic()
    msg_key = f"{getattr(msg, 'message_id', '')}:{msg.chat_id}:{msg.text[:50] if msg.text else ''}"
    if msg_key in _RECENTLY_PROCESSED:
        if now - _RECENTLY_PROCESSED[msg_key] < _PROCESSED_TTL_SECONDS:
            logger.debug("project_ws.duplicate_skipped", message_id=getattr(msg, "message_id", ""), chat_id=msg.chat_id)
            return
    _RECENTLY_PROCESSED[msg_key] = now
    # Clean up old entries
    for key, ts in list(_RECENTLY_PROCESSED.items()):
        if now - ts >= _PROCESSED_TTL_SECONDS:
            del _RECENTLY_PROCESSED[key]

    from hive.agent.config import build_scout_config
    from hive.config import load_group_config, load_project_config
    from hive.errors import NotFoundError

    async with session_factory() as session:
        group = await queries.get_group_by_chat_and_app(session, msg.chat_id, app_id)

    if group is None:
        logger.info(
            "project_ws.group_not_found",
            hint="Add this chat_id as a Scout in Settings → Scouts → Add Scout",
            chat_id=msg.chat_id,
            app_id=app_id,
        )
        return
    group_row = _as_group_row(group)

    # S1/S2/S3 sensitivity gate — classify before entering LLM context
    from hive.security.message_classifier import MessageClassifier

    _sensitivity, _text_for_scout = MessageClassifier().classify(msg.text)
    if _sensitivity == "S3":
        logger.warning(
            "project_ws.s3_message_blocked",
            chat_id=msg.chat_id,
            preview=msg.text[:40],
        )
        return  # Drop silently

    if msg.provider == "feishu" and msg.message_id:
        await record_deterministic_group_signal(
            msg=msg.model_copy(update={"text": _text_for_scout}),
            group_row=group_row,
            session_factory=session_factory,
        )

    group_config = load_group_config(group_row.project_id, group_row.chat_id, workspace=workspace)
    try:
        project_config = load_project_config(group_row.project_id, workspace=workspace)
    except NotFoundError:
        project_config = {}
    async with session_factory() as _s:
        scout_ai = await resolve_scout_ai_settings(
            _s,
            project_id=group_row.project_id,
            group_id=group_row.chat_id,
            group_config=group_config,
            group_uuid=group_row.id,
            project_config=project_config,
        )
    config = build_scout_config(
        group_row.project_id,
        group_row.chat_id,
        group_config,
        group_uuid=group_row.id,
        project_config=project_config,
        project_root=(workspace / group_row.project_id) if workspace is not None else None,
        llm=llm_config_from_effective_settings(scout_ai),
        profile_name=scout_ai.effective_profile,
        llm_source=scout_ai.effective_source,
    )
    scout = await pool.get_or_create(config)

    # WAL: persist post-classification text before dispatch
    scout_inbox_id: int | None = None
    conversation_id: str | None = None
    if msg.message_id:
        async with session_factory() as _s:
            _row = await queries.insert_inbox_message(
                _s,
                message_source_id=msg.message_id,
                provider=msg.provider,
                source=msg.conversation_source,
                chat_id=msg.chat_id,
                sender_id=msg.sender_id,
                sender_name=msg.sender_name,
                text=_text_for_scout,
                is_private=False,
                role="scout",
                project_id=group_row.project_id,
                group_id=group_row.id,
            )
        if _row is None:
            logger.debug("project_ws.group_dedup_by_inbox", message_id=msg.message_id)
            return
        scout_inbox_id = _as_inbox_row(_row).id
    async with session_factory() as _s:
        conversation = await queries.choose_conversation_session(
            _s,
            project_id=group_row.project_id,
            agent_id=config.agent_id,
            agent_role="scout",
            source=msg.conversation_source,
            counterparty_id=None,
            counterparty_name=group_row.name,
            group_id=group_row.id,
            manual_reset=_is_manual_session_reset(msg.text),
        )
        await queries.append_conversation_message(
            _s,
            conversation=conversation,
            project_id=group_row.project_id,
            agent_id=config.agent_id,
            trace_id=get_trace_id(),
            role="user",
            content_text=_text_for_scout,
            sender_id=msg.sender_id,
            sender_name=msg.sender_name,
            message_source_id=msg.message_id,
        )
        await _s.commit()
        conversation_id = _as_conversation_session_row(conversation).id

    # Inject the active IM adapter into send_message so Scout can send follow-up messages.
    scout_tools = cast(_ToolRegistryRow | None, scout.tools)
    if scout_tools is not None:
        send_message_tool = scout_tools._tools.get("send_message")
        if send_message_tool is not None:
            send_message_tool._im_adapter = feishu

    async def _run_scout() -> None:
        message_id = msg.message_id
        reaction_id = await feishu.add_reaction(message_id) if message_id is not None else None
        send_flag_token = send_message_fired.set(False)
        try:
            logger.info("project_ws.scout_start", chat_id=msg.chat_id, message=_text_for_scout[:50])
            reply = await scout.run(_text_for_scout, sender=msg.sender_name, session_id=conversation_id)
            if conversation_id is not None:
                async with session_factory() as _s:
                    await queries.bind_trace_llm_usage_to_session(
                        _s,
                        project_id=group_row.project_id,
                        trace_id=get_trace_id(),
                        session_id=conversation_id,
                    )
            if reply:
                if send_message_fired.get():
                    logger.info("project_ws.scout_reply_suppressed_after_tool_send", chat_id=msg.chat_id)
                else:
                    await feishu.send_text(msg.chat_id, reply)
                    logger.info("project_ws.scout_reply_sent", chat_id=msg.chat_id, reply_length=len(reply))
                    if conversation_id is not None:
                        async with session_factory() as _s:
                            conversation = await queries.get_conversation_session(
                                _s, project_id=group_row.project_id, session_id=conversation_id
                            )
                            if conversation is not None:
                                await queries.append_conversation_message(
                                    _s,
                                    conversation=conversation,
                                    project_id=group_row.project_id,
                                    agent_id=config.agent_id,
                                    trace_id=get_trace_id(),
                                    role="assistant",
                                    content_text=reply,
                                    sender_id=None,
                                    sender_name="Scout",
                                    message_source_id=None,
                                )
                                await _s.commit()
            elif send_message_fired.get():
                logger.info("project_ws.scout_replied_via_tool", chat_id=msg.chat_id)
            else:
                # Scout didn't generate a reply - send a fallback message
                fallback_msg = (
                    "Sorry, I couldn't process that request. My capabilities include: answering questions, "
                    "querying data, and recording signals. If needed, please contact the Keeper."
                )
                await feishu.send_text(msg.chat_id, fallback_msg)
                logger.info("project_ws.scout_fallback", chat_id=msg.chat_id)
                if conversation_id is not None:
                    async with session_factory() as _s:
                        conversation = await queries.get_conversation_session(
                            _s, project_id=group_row.project_id, session_id=conversation_id
                        )
                        if conversation is not None:
                            await queries.append_conversation_message(
                                _s,
                                conversation=conversation,
                                project_id=group_row.project_id,
                                agent_id=config.agent_id,
                                trace_id=get_trace_id(),
                                role="assistant",
                                content_text=fallback_msg,
                                sender_id=None,
                                sender_name="Scout",
                                message_source_id=None,
                            )
                            await _s.commit()
            if scout_inbox_id is not None:
                async with session_factory() as _s:
                    await queries.mark_inbox_done(_s, scout_inbox_id)
        except Exception as exc:
            logger.error("project_ws.scout_error", chat_id=msg.chat_id, error=str(exc), exc_info=True)
            if conversation_id is not None:
                async with session_factory() as _s:
                    await queries.bind_trace_llm_usage_to_session(
                        _s,
                        project_id=group_row.project_id,
                        trace_id=get_trace_id(),
                        session_id=conversation_id,
                    )
            if scout_inbox_id is not None:
                async with session_factory() as _s:
                    await queries.mark_inbox_failed(_s, scout_inbox_id, f"{type(exc).__name__}: {exc}")
            # Send error message to user
            error_msg = (
                "An error occurred while processing your request. Please try again later or contact the administrator."
            )
            try:
                await feishu.send_text(msg.chat_id, error_msg)
                if conversation_id is not None:
                    async with session_factory() as _s:
                        conversation = await queries.get_conversation_session(
                            _s, project_id=group_row.project_id, session_id=conversation_id
                        )
                        if conversation is not None:
                            await queries.append_conversation_message(
                                _s,
                                conversation=conversation,
                                project_id=group_row.project_id,
                                agent_id=config.agent_id,
                                trace_id=get_trace_id(),
                                role="assistant",
                                content_text=error_msg,
                                sender_id=None,
                                sender_name="Scout",
                                message_source_id=None,
                            )
                            await _s.commit()
            except Exception:
                pass
        finally:
            send_message_fired.reset(send_flag_token)
            if reaction_id and message_id is not None:
                await feishu.remove_reaction(message_id, reaction_id)

    task = asyncio.create_task(_run_scout())
    _BACKGROUND_TASKS.add(task)
    task.add_done_callback(_BACKGROUND_TASKS.discard)
