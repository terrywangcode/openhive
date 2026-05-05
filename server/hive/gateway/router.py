"""Gateway message router — maps incoming IM messages to the correct handler.

Routing logic:
  Private message:
    1. AuthChecker.is_authorized() on the provider-aware sender identity
    2. If bound to a project → route to Keeper
    3. Otherwise → route to GatewayBot (admission reminders / navigation / help)
  Group message:
    1. Look up registered group → route to Scout
    2. Unregistered group → silently ignore
"""

from __future__ import annotations

import asyncio
import inspect
import time
from collections.abc import Awaitable, Callable, Mapping
from typing import TYPE_CHECKING, Protocol, cast

import structlog

from hive.agent.ai_settings import (
    llm_config_from_effective_settings,
    resolve_keeper_ai_settings,
    resolve_scout_ai_settings,
)
from hive.agent.config import build_keeper_config, build_scout_config
from hive.agent.tools.scout_tools import send_message_fired
from hive.channels import ConversationKind, EndpointBinding, InboundMessage, ProviderIdentity
from hive.config import load_group_config, load_project_config
from hive.db import queries
from hive.errors import CredentialUnavailableError, NotFoundError
from hive.tracing import get_trace_id

if TYPE_CHECKING:
    from hive.gateway.auth import AuthChecker
    from hive.gateway.bot import GatewayBot
    from hive.gateway.im_adapter import IMAdapter
    from hive.gateway.rate_limiter import GatewayRateLimiter
    from hive.pool.base import AgentPool

logger = structlog.get_logger("hive.gateway.router")

# Deduplication: track recently processed message_ids to prevent duplicate handling
# when both global WS and project WS try to process the same message via fallback
_RECENTLY_PROCESSED: dict[str, float] = {}
_PROCESSED_TTL_SECONDS = 5.0

# Keep strong references to background agent tasks to prevent GC before completion.
# Python's event loop only holds weak references to tasks; without this set a
# long-running task (e.g. multi-turn tool calls) can be garbage-collected mid-flight.
_BACKGROUND_TASKS: set[asyncio.Task] = set()

logger = structlog.get_logger("hive.gateway.router")

_UNAUTHORIZED_MSG = (
    "Hello, Hive platform is currently only available to authorized users.\n\n"
    "If you have an invite code, please reply: invite code XXXX\n"
    "If not, please contact the platform administrator to get access."
)
_DIRECT_PROVIDER_UNSUPPORTED_MSG = (
    "Direct Keeper and GatewayBot chats are not enabled for this provider yet. "
    "This provider currently supports registered group routing only."
)
_SUPPORTED_DIRECT_PROVIDERS = {"feishu", "dingtalk", "telegram"}

class _ProjectRow(Protocol):
    id: str


class _ProjectPmBindingRow(Protocol):
    external_user_id: str | None
    feishu_user_id: str | None
    provider: str | None


class _GroupRow(Protocol):
    id: str
    project_id: str
    chat_id: str
    name: str | None
    im_platform: str | None
    feishu_app_id: str | None


class _InboxRow(Protocol):
    id: int


class _ConversationRow(Protocol):
    id: str


class _ToolRegistryView(Protocol):
    _tools: Mapping[str, object]


class _BindableSendMessageTool(Protocol):
    def bind_channel_context(self, *, im_adapter: IMAdapter, thread_id: str | None = None) -> None: ...


def _as_project_row(row: object) -> _ProjectRow:
    return cast(_ProjectRow, row)


def _as_project_pm_binding_row(row: object) -> _ProjectPmBindingRow:
    return cast(_ProjectPmBindingRow, row)


def _as_group_row(row: object) -> _GroupRow:
    return cast(_GroupRow, row)


def _as_inbox_row(row: object) -> _InboxRow:
    return cast(_InboxRow, row)


def _as_conversation_row(row: object) -> _ConversationRow:
    return cast(_ConversationRow, row)


def _as_tool_registry_view(value: object) -> _ToolRegistryView:
    return cast(_ToolRegistryView, value)


def _is_manual_session_reset(text: str) -> bool:
    """Return True when the message explicitly asks for a fresh session."""
    return text.strip() == "/new"


async def _record_deterministic_group_signal(
    *,
    msg: InboundMessage,
    group_row: _GroupRow,
    session_factory,
) -> None:
    """Persist an authorized group message as a signal before Scout LLM routing."""
    from hive.agent.scope import AgentScope
    from hive.connectors.feishu_source import (
        FEISHU_GROUP_MESSAGE_SOURCE_CONNECTOR_ID,
        FeishuGroupMessageSourceConnector,
    )
    from hive.connectors.source import NormalizedSignalIngestionService, SourceBindingStore
    from hive.db.scoped import ScopedDB

    db = ScopedDB(AgentScope(project_id=group_row.project_id), session_factory=session_factory)
    source_binding = await SourceBindingStore(db).find_enabled_binding_for_external_ref(
        connector_id=FEISHU_GROUP_MESSAGE_SOURCE_CONNECTOR_ID,
        external_ref={"chat_id": msg.conversation_id},
    )
    source_binding_id = str(source_binding["id"]) if source_binding is not None else None
    connector = FeishuGroupMessageSourceConnector()
    signal = connector.normalize_inbound(
        project_id=group_row.project_id,
        message=msg,
        source_binding_id=source_binding_id,
        group_display_name=group_row.name if isinstance(group_row.name, str) else None,
        metadata={"group_binding_id": group_row.id},
    )
    if signal is None:
        return
    try:
        result = await NormalizedSignalIngestionService(db).ingest(signal)
    except Exception as exc:
        logger.error(
            "router.deterministic_signal_ingest_failed",
            project_id=group_row.project_id,
            group_id=group_row.id,
            message_id=msg.message_id,
            error=str(exc),
            exc_info=True,
        )
        return
    logger.debug(
        "router.deterministic_signal_ingested",
        project_id=group_row.project_id,
        group_id=group_row.id,
        message_id=msg.message_id,
        status=result.status,
        signal_id=result.signal_id,
    )


def _normalize_inbound(msg: InboundMessage, *, provider_app_id: str | None = None) -> InboundMessage:
    """Coerce gateway inputs into one normalized provider-neutral message."""
    return InboundMessage.from_gateway_message(msg, provider_app_id=provider_app_id)


async def _await_if_needed[T](result: T | Awaitable[T]) -> T:
    """Await helper calls only when the patched object is awaitable."""
    if inspect.isawaitable(result):
        return await result
    return result


async def _run_with_typing_reaction(
    *,
    msg: InboundMessage,
    feishu: IMAdapter,
    operation: Callable[[], Awaitable[None]],
) -> None:
    """Show Feishu's transient Typing reaction for one router-handled action."""
    reaction_id: str | None = None
    message_id = getattr(msg, "message_id", None)
    if message_id:
        reaction_id = await _await_if_needed(feishu.add_reaction(message_id))
    try:
        await operation()
    finally:
        if reaction_id and message_id:
            await _await_if_needed(feishu.remove_reaction(message_id, reaction_id))


async def _reply_to_inbound(*, adapter: IMAdapter, msg: InboundMessage, text: str) -> None:
    """Send a provider-native reply that preserves threading when supported."""
    await _await_if_needed(adapter.reply(msg, text))


async def route_message(
    msg: InboundMessage,
    pool: AgentPool,
    gateway_bot: GatewayBot,
    auth: AuthChecker,
    feishu: IMAdapter,
    session_factory,
    workspace=None,
    rate_limiter: GatewayRateLimiter | None = None,
    app_id: str = "",
) -> None:
    """Dispatch *msg* to the appropriate agent or bot handler.

    Private messages are subject to authorisation checks.
    Group messages are routed to the registered Scout (if any), otherwise silently dropped.
    app_id identifies which IM app received the message, used for Scout routing.
    """
    normalized_msg = _normalize_inbound(msg, provider_app_id=app_id or None)
    if normalized_msg.conversation_kind == ConversationKind.DIRECT:
        await _route_private(
            normalized_msg,
            pool,
            gateway_bot,
            auth,
            feishu,
            session_factory,
            workspace,
            rate_limiter,
        )
    else:
        await _route_group(
            normalized_msg,
            pool,
            feishu,
            session_factory,
            workspace,
            rate_limiter,
            app_id=app_id,
        )


async def _route_private(
    msg: InboundMessage,
    pool: AgentPool,
    gateway_bot: GatewayBot,
    auth: AuthChecker,
    feishu: IMAdapter,
    session_factory,
    workspace,
    rate_limiter: GatewayRateLimiter | None = None,
) -> None:
    msg = _normalize_inbound(msg)
    provider_identity = ProviderIdentity.from_inbound(msg)
    sender_name = msg.sender_name

    if msg.provider not in _SUPPORTED_DIRECT_PROVIDERS:
        logger.info("router.private_provider_not_supported", provider=msg.provider, sender_id=msg.sender_id)
        await feishu.reply(msg, _DIRECT_PROVIDER_UNSUPPORTED_MSG)
        return

    # Step 0: Per-user rate check (private messages)
    if rate_limiter is not None and not rate_limiter.check_user(msg.sender_id):
        logger.warning("router.rate_limited_user", sender_id=msg.sender_id)
        await feishu.reply(
            msg,
            "Message sent too frequently. Please try again later."
            f" (Rate limit: {rate_limiter.user_retry_after(msg.sender_id)} seconds)",
        )
        return

    # Step 1: Authorisation check
    is_authed = await auth.is_authorized(provider_identity)

    if not is_authed:
        # Try invite code redemption first
        handled = await gateway_bot.try_handle_invite_code(msg)
        if not handled:
            await feishu.reply(msg, _UNAUTHORIZED_MSG)
        return

    # Step 2: Check project binding
    async with session_factory() as session:
        bound_routes = await queries.list_project_pm_bindings_for_external_identity(
            session,
            provider=provider_identity.provider,
            external_user_id=provider_identity.actor_id,
        )

    matched_projects: list[_ProjectRow] = []
    for project, pm_binding in bound_routes:
        project_row = _as_project_row(project)
        binding_row = _as_project_pm_binding_row(pm_binding)
        if EndpointBinding.for_keeper(
            project_id=project_row.id,
            actor_id=binding_row.external_user_id or binding_row.feishu_user_id or provider_identity.actor_id,
            provider=binding_row.provider or "feishu",
            provider_app_id=provider_identity.provider_app_id,
        ).matches_inbound(
            msg,
            provider=provider_identity.provider,
            provider_app_id=provider_identity.provider_app_id,
        ):
            matched_projects.append(project_row)

    project = matched_projects[0] if len(matched_projects) == 1 else None

    if len(matched_projects) > 1:
        logger.info(
            "router.private_multi_project_binding",
            sender_id=msg.sender_id,
            project_ids=[project.id for project in matched_projects],
        )
        await _reply_to_inbound(
            adapter=feishu,
            msg=msg,
            text=(
                "This external account is paired with multiple projects. "
                "Please use the dedicated Keeper bot for the specific project instead of the global bot."
            ),
        )
        return

    if project:
        # Bound to a project → route to Keeper
        logger.info(
            "router.private_to_keeper",
            project_id=project.id,
            sender_id=msg.sender_id,
            text_preview=msg.text[:60],
        )
        project_config = load_project_config(project.id, workspace=workspace)
        async with session_factory() as _s:
            keeper_ai = await resolve_keeper_ai_settings(
                _s,
                project_id=project.id,
                project_config=project_config,
            )
        config = build_keeper_config(
            project.id,
            project_config,
            project_root=(workspace / project.id) if workspace is not None else None,
            llm=llm_config_from_effective_settings(keeper_ai),
            profile_name=keeper_ai.effective_profile,
            llm_source=keeper_ai.effective_source,
        )
        try:
            keeper = await pool.get_or_create(config)
        except CredentialUnavailableError as exc:
            logger.error("router.keeper_credential_error", project_id=project.id, error=str(exc))
            await _reply_to_inbound(
                adapter=feishu,
                msg=msg,
                text=(
                    "Keeper is currently unavailable: the LLM API key is not configured. "
                    "Please ask the platform administrator to check the server environment."
                ),
            )
            return

        # WAL: persist before dispatch so recovery can replay on crash
        inbox_id: int | None = None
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
                    sender_name=sender_name,
                    text=msg.text,
                    is_private=True,
                    role="keeper",
                    project_id=project.id,
                    group_id=None,
                )
            if _row is None:
                logger.debug("router.private_dedup_by_inbox", message_id=msg.message_id)
                return
            inbox_id = _as_inbox_row(_row).id
        async with session_factory() as _s:
            conversation = await queries.choose_conversation_session(
                _s,
                project_id=project.id,
                agent_id=config.agent_id,
                agent_role="keeper",
                source=msg.conversation_source,
                counterparty_id=msg.sender_id,
                counterparty_name=sender_name,
                group_id=None,
                manual_reset=_is_manual_session_reset(msg.text),
            )
            await queries.append_conversation_message(
                _s,
                conversation=conversation,
                project_id=project.id,
                agent_id=config.agent_id,
                trace_id=get_trace_id(),
                role="user",
                content_text=msg.text,
                sender_id=msg.sender_id,
                sender_name=sender_name,
                message_source_id=msg.message_id,
            )
            await _s.commit()
            conversation_id = _as_conversation_row(conversation).id

        async def _run_keeper() -> None:
            async def _keeper_operation() -> None:
                try:
                    logger.info("router.keeper_run_started", project_id=project.id)
                    reply = await keeper.run(msg.text, sender=sender_name, session_id=conversation_id)
                    if conversation_id is not None:
                        async with session_factory() as _s:
                            await _await_if_needed(
                                queries.bind_trace_llm_usage_to_session(
                                    _s,
                                    project_id=project.id,
                                    trace_id=get_trace_id(),
                                    session_id=conversation_id,
                                )
                            )
                    logger.info(
                        "router.keeper_run_finished",
                        project_id=project.id,
                        reply_length=len(reply) if reply else 0,
                        reply_preview=reply[:80] if reply else "<empty>",
                    )
                    if reply:
                        await _reply_to_inbound(adapter=feishu, msg=msg, text=reply)
                        logger.info("router.keeper_reply_sent", project_id=project.id)
                        if conversation_id is not None:
                            async with session_factory() as _s:
                                conversation = await queries.get_conversation_session(
                                    _s, project_id=project.id, session_id=conversation_id
                                )
                                if conversation is not None:
                                    await queries.append_conversation_message(
                                        _s,
                                        conversation=conversation,
                                        project_id=project.id,
                                        agent_id=config.agent_id,
                                        trace_id=get_trace_id(),
                                        role="assistant",
                                        content_text=reply,
                                        sender_id=None,
                                        sender_name="Keeper",
                                        message_source_id=None,
                                    )
                                    await _s.commit()
                    else:
                        fallback = (
                            "I processed your request but couldn't generate a response. Please rephrase or try again."
                        )
                        await _reply_to_inbound(adapter=feishu, msg=msg, text=fallback)
                        if conversation_id is not None:
                            async with session_factory() as _s:
                                conversation = await queries.get_conversation_session(
                                    _s, project_id=project.id, session_id=conversation_id
                                )
                                if conversation is not None:
                                    await queries.append_conversation_message(
                                        _s,
                                        conversation=conversation,
                                        project_id=project.id,
                                        agent_id=config.agent_id,
                                        trace_id=get_trace_id(),
                                        role="assistant",
                                        content_text=fallback,
                                        sender_id=None,
                                        sender_name="Keeper",
                                        message_source_id=None,
                                    )
                                    await _s.commit()
                    if inbox_id is not None:
                        async with session_factory() as _s:
                            await queries.mark_inbox_done(_s, inbox_id)
                except Exception as exc:
                    logger.error(
                        "router.keeper_error",
                        project_id=project.id,
                        error_type=type(exc).__name__,
                        error=str(exc),
                        exc_info=True,
                    )
                    if conversation_id is not None:
                        async with session_factory() as _s:
                            await _await_if_needed(
                                queries.bind_trace_llm_usage_to_session(
                                    _s,
                                    project_id=project.id,
                                    trace_id=get_trace_id(),
                                    session_id=conversation_id,
                                )
                            )
                    if inbox_id is not None:
                        async with session_factory() as _s:
                            await queries.mark_inbox_failed(_s, inbox_id, f"{type(exc).__name__}: {exc}")
                    try:
                        error_text = f"Keeper encountered an error: {type(exc).__name__}. Please check the server logs."
                        await _reply_to_inbound(adapter=feishu, msg=msg, text=error_text)
                        if conversation_id is not None:
                            async with session_factory() as _s:
                                conversation = await queries.get_conversation_session(
                                    _s, project_id=project.id, session_id=conversation_id
                                )
                                if conversation is not None:
                                    await queries.append_conversation_message(
                                        _s,
                                        conversation=conversation,
                                        project_id=project.id,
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

            await _run_with_typing_reaction(msg=msg, feishu=feishu, operation=_keeper_operation)

        task = asyncio.create_task(_run_keeper())
        _BACKGROUND_TASKS.add(task)
        task.add_done_callback(_BACKGROUND_TASKS.discard)
    else:
        # No project yet → GatewayBot handles admission reminders, navigation, and help
        await _run_with_typing_reaction(
            msg=msg,
            feishu=feishu,
            operation=lambda: gateway_bot.handle(msg),
        )


async def _route_group(
    msg: InboundMessage,
    pool: AgentPool,
    feishu: IMAdapter,
    session_factory,
    workspace,
    rate_limiter: GatewayRateLimiter | None = None,
    app_id: str = "",
) -> None:
    msg = _normalize_inbound(msg, provider_app_id=app_id or None)
    # Deduplication: skip if this message was recently processed
    # Use message_id if available, otherwise fall back to text hash
    now = time.monotonic()
    msg_key = f"{getattr(msg, 'message_id', '')}:{msg.chat_id}:{msg.text[:50] if msg.text else ''}"
    if msg_key in _RECENTLY_PROCESSED:
        if now - _RECENTLY_PROCESSED[msg_key] < _PROCESSED_TTL_SECONDS:
            logger.debug("router.duplicate_skipped", message_id=getattr(msg, "message_id", ""), chat_id=msg.chat_id)
            return
    _RECENTLY_PROCESSED[msg_key] = now
    # Clean up old entries
    for key, ts in list(_RECENTLY_PROCESSED.items()):
        if now - ts >= _PROCESSED_TTL_SECONDS:
            del _RECENTLY_PROCESSED[key]

    # Per-group rate check — silently drop if exceeded
    if rate_limiter is not None and not rate_limiter.check_group(msg.chat_id):
        logger.warning("router.rate_limited_group", chat_id=msg.chat_id)
        return

    async with session_factory() as session:
        if msg.provider == "feishu" and app_id:
            group = await queries.get_group_by_chat_and_app(session, msg.chat_id, app_id)
        elif msg.provider == "feishu":
            group = await queries.get_group_by_chat_id(session, msg.chat_id)
        else:
            group = await queries.get_group_by_chat_and_provider(
                session,
                chat_id=msg.chat_id,
                provider=msg.provider,
            )

    if group is None:
        # Unregistered group — silently ignore
        return

    group_row = _as_group_row(group)
    binding = EndpointBinding.for_scout_group(
        project_id=group_row.project_id,
        group_binding_id=group_row.id,
        conversation_id=group_row.chat_id,
        provider=group_row.im_platform or msg.provider or "feishu",
        provider_app_id=group_row.feishu_app_id,
    )
    if not binding.matches_inbound(
        msg,
        provider_app_id=app_id or getattr(msg, "provider_app_id", None),
    ):
        logger.warning(
            "router.group_binding_mismatch",
            group_id=group_row.id,
            chat_id=group_row.chat_id,
            app_id=app_id or getattr(msg, "provider_app_id", None),
            binding_app_id=binding.provider_app_id,
        )
        return

    # S1/S2/S3 sensitivity gate — classify before entering LLM context
    from hive.security.message_classifier import MessageClassifier

    _sensitivity, _text_for_scout = MessageClassifier().classify(msg.text)
    if _sensitivity == "S3":
        logger.warning(
            "router.s3_message_blocked",
            chat_id=msg.chat_id,
            preview=msg.text[:40],
        )
        return  # Drop silently; PM notification is a Phase 2 enhancement

    if msg.provider == "feishu" and msg.message_id:
        await _record_deterministic_group_signal(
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
            logger.debug("router.group_dedup_by_inbox", message_id=msg.message_id)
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
        conversation_id = _as_conversation_row(conversation).id

    # Inject the active IM adapter into send_message so Scout can send follow-up messages.
    _send_msg_tool = None
    tool_registry = _as_tool_registry_view(scout.tools) if scout.tools is not None else None
    if tool_registry is not None and "send_message" in tool_registry._tools:
        _send_msg_tool = tool_registry._tools["send_message"]
        if hasattr(_send_msg_tool, "bind_channel_context"):
            _bindable_tool = cast(_BindableSendMessageTool, _send_msg_tool)
            _bindable_tool.bind_channel_context(im_adapter=feishu, thread_id=msg.thread_id)
        else:  # pragma: no cover - compatibility shim for older tool instances
            setattr(_send_msg_tool, "_im_adapter", feishu)

    async def _run_scout() -> None:
        send_flag_token = send_message_fired.set(False)

        async def _scout_operation() -> None:
            try:
                logger.info("router.scout_start", group_id=group_row.id, message=_text_for_scout[:50])
                reply = await scout.run(_text_for_scout, sender=msg.sender_name, session_id=conversation_id)
                if conversation_id is not None:
                    async with session_factory() as _s:
                        await _await_if_needed(
                            queries.bind_trace_llm_usage_to_session(
                                _s,
                                project_id=group_row.project_id,
                                trace_id=get_trace_id(),
                                session_id=conversation_id,
                            )
                        )
                if reply:
                    if send_message_fired.get():
                        logger.info("router.scout_reply_suppressed_after_tool_send", group_id=group_row.id)
                    else:
                        await _reply_to_inbound(adapter=feishu, msg=msg, text=reply)
                        logger.info("router.scout_reply_sent", group_id=group_row.id, reply_length=len(reply))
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
                elif _send_msg_tool and send_message_fired.get():
                    # Scout already delivered the reply via send_message — no fallback needed.
                    logger.info("router.scout_replied_via_tool", group_id=group_row.id)
                else:
                    # Scout produced no text reply and didn't call send_message — send fallback.
                    fallback_msg = (
                        "Sorry, I couldn't process that request. My capabilities include: answering questions, "
                        "querying data, and recording signals. If needed, please contact the Keeper."
                    )
                    await _reply_to_inbound(adapter=feishu, msg=msg, text=fallback_msg)
                    logger.info("router.scout_fallback", group_id=group_row.id)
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
                logger.error("router.scout_error", group_id=group_row.id, error=str(exc), exc_info=True)
                if conversation_id is not None:
                    async with session_factory() as _s:
                        await _await_if_needed(
                            queries.bind_trace_llm_usage_to_session(
                                _s,
                                project_id=group_row.project_id,
                                trace_id=get_trace_id(),
                                session_id=conversation_id,
                            )
                        )
                if scout_inbox_id is not None:
                    async with session_factory() as _s:
                        await queries.mark_inbox_failed(_s, scout_inbox_id, f"{type(exc).__name__}: {exc}")
                # Send error message to user
                try:
                    error_text = "An error occurred while processing your request. Please try again later."
                    await _reply_to_inbound(adapter=feishu, msg=msg, text=error_text)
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
                                    content_text=error_text,
                                    sender_id=None,
                                    sender_name="Scout",
                                    message_source_id=None,
                                )
                                await _s.commit()
                except Exception:
                    pass

        try:
            await _run_with_typing_reaction(msg=msg, feishu=feishu, operation=_scout_operation)
        finally:
            send_message_fired.reset(send_flag_token)

    task = asyncio.create_task(_run_scout())
    _BACKGROUND_TASKS.add(task)
    task.add_done_callback(_BACKGROUND_TASKS.discard)
