"""Gateway message router — maps incoming Feishu messages to the correct handler.

Routing logic:
  Private message:
    1. AuthChecker.is_authorized() → reject unknown users with invite-code prompt
    2. If bound to a project → route to Keeper
    3. Otherwise → route to GatewayBot (project creation / help)
  Group message:
    1. Look up registered group → route to Scout
    2. Unregistered group → silently ignore
"""

from __future__ import annotations

import asyncio
import time
from typing import TYPE_CHECKING

import structlog

from hive.agent.config import build_keeper_config, build_scout_config
from hive.agent.tools.scout_tools import send_message_fired
from hive.config import load_group_config, load_project_config
from hive.db import queries
from hive.errors import CredentialUnavailableError, NotFoundError

if TYPE_CHECKING:
    from hive.gateway.auth import AuthChecker
    from hive.gateway.bot import GatewayBot
    from hive.gateway.feishu import FeishuClient, FeishuMessage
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


async def route_message(
    msg: FeishuMessage,
    pool: AgentPool,
    gateway_bot: GatewayBot,
    auth: AuthChecker,
    feishu: FeishuClient,
    session_factory,
    workspace=None,
    rate_limiter: GatewayRateLimiter | None = None,
    app_id: str = "",
) -> None:
    """Dispatch *msg* to the appropriate agent or bot handler.

    Private messages are subject to authorisation checks.
    Group messages are routed to the registered Scout (if any), otherwise silently dropped.
    app_id identifies which Feishu App received the message, used for Scout routing.
    """
    if msg.is_private:
        await _route_private(
            msg, pool, gateway_bot, auth, feishu, session_factory, workspace, rate_limiter
        )
    else:
        await _route_group(msg, pool, feishu, session_factory, workspace, rate_limiter, app_id=app_id)


async def _route_private(
    msg: FeishuMessage,
    pool: AgentPool,
    gateway_bot: GatewayBot,
    auth: AuthChecker,
    feishu: FeishuClient,
    session_factory,
    workspace,
    rate_limiter: GatewayRateLimiter | None = None,
) -> None:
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
    is_authed = await auth.is_authorized(msg.sender_id)

    if not is_authed:
        # Try invite code redemption first
        handled = await gateway_bot.try_handle_invite_code(msg)
        if not handled:
            await feishu.reply(msg, _UNAUTHORIZED_MSG)
        return

    # Step 2: Check project binding
    async with session_factory() as session:
        project = await queries.get_project_by_pm_user(session, msg.sender_id)

    if project:
        # Bound to a project → route to Keeper
        logger.info(
            "router.private_to_keeper",
            project_id=project.id,
            sender_id=msg.sender_id,
            text_preview=msg.text[:60],
        )
        project_config = load_project_config(project.id, workspace=workspace)
        config = build_keeper_config(project.id, project_config)
        try:
            keeper = await pool.get_or_create(config)
        except CredentialUnavailableError as exc:
            logger.error("router.keeper_credential_error", project_id=project.id, error=str(exc))
            await feishu.send_text(
                msg.chat_id,
                "Keeper is currently unavailable: the LLM API key is not configured. "
                "Please ask the platform administrator to check the server environment.",
            )
            return

        # WAL: persist before dispatch so recovery can replay on crash
        inbox_id: int | None = None
        if msg.message_id:
            async with session_factory() as _s:
                _row = await queries.insert_inbox_message(
                    _s,
                    feishu_message_id=msg.message_id,
                    chat_id=msg.chat_id,
                    sender_id=msg.sender_id,
                    sender_name=msg.sender_name,
                    text=msg.text,
                    is_private=True,
                    role="keeper",
                    project_id=project.id,
                    group_id=None,
                )
            if _row is None:
                logger.debug("router.private_dedup_by_inbox", message_id=msg.message_id)
                return
            inbox_id = _row.id

        async def _run_keeper() -> None:
            try:
                logger.info("router.keeper_run_started", project_id=project.id)
                reply = await keeper.run(msg.text, sender=msg.sender_name)
                logger.info(
                    "router.keeper_run_finished",
                    project_id=project.id,
                    reply_length=len(reply) if reply else 0,
                    reply_preview=reply[:80] if reply else "<empty>",
                )
                if reply:
                    await feishu.send_text(msg.chat_id, reply)
                    logger.info("router.keeper_reply_sent", project_id=project.id)
                else:
                    await feishu.send_text(
                        msg.chat_id,
                        "I processed your request but couldn't generate a response. "
                        "Please rephrase or try again.",
                    )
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
                if inbox_id is not None:
                    async with session_factory() as _s:
                        await queries.mark_inbox_failed(_s, inbox_id, f"{type(exc).__name__}: {exc}")
                try:
                    await feishu.send_text(
                        msg.chat_id,
                        f"Keeper encountered an error: {type(exc).__name__}. "
                        "Please check the server logs.",
                    )
                except Exception:
                    pass

        task = asyncio.create_task(_run_keeper())
        _BACKGROUND_TASKS.add(task)
        task.add_done_callback(_BACKGROUND_TASKS.discard)
    else:
        # No project yet → GatewayBot handles project creation / help
        await gateway_bot.handle(msg)


async def _route_group(
    msg: FeishuMessage,
    pool: AgentPool,
    feishu: FeishuClient,
    session_factory,
    workspace,
    rate_limiter: GatewayRateLimiter | None = None,
    app_id: str = "",
) -> None:
    # Deduplication: skip if this message was recently processed
    # Use message_id if available, otherwise fall back to text hash
    now = time.monotonic()
    msg_key = f"{getattr(msg, 'message_id', '')}:{msg.chat_id}:{msg.text[:50] if msg.text else ''}"
    if msg_key in _RECENTLY_PROCESSED:
        if now - _RECENTLY_PROCESSED[msg_key] < _PROCESSED_TTL_SECONDS:
            logger.debug("router.duplicate_skipped", message_id=getattr(msg, 'message_id', ''), chat_id=msg.chat_id)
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
        if app_id:
            group = await queries.get_group_by_chat_and_app(session, msg.chat_id, app_id)
        else:
            group = await queries.get_group_by_chat_id(session, msg.chat_id)

    if group is None:
        # Unregistered group — silently ignore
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

    group_config = load_group_config(group.project_id, group.chat_id, workspace=workspace)
    try:
        project_config = load_project_config(group.project_id, workspace=workspace)
    except NotFoundError:
        project_config = {}
    config = build_scout_config(
        group.project_id,
        group.chat_id,
        group_config,
        group_uuid=group.id,
        project_config=project_config,
    )
    scout = await pool.get_or_create(config)

    # WAL: persist post-classification text before dispatch
    scout_inbox_id: int | None = None
    if msg.message_id:
        async with session_factory() as _s:
            _row = await queries.insert_inbox_message(
                _s,
                feishu_message_id=msg.message_id,
                chat_id=msg.chat_id,
                sender_id=msg.sender_id,
                sender_name=msg.sender_name,
                text=_text_for_scout,
                is_private=False,
                role="scout",
                project_id=group.project_id,
                group_id=group.id,
            )
        if _row is None:
            logger.debug("router.group_dedup_by_inbox", message_id=msg.message_id)
            return
        scout_inbox_id = _row.id

    # Inject the feishu_client into send_message tool so Scout can reply proactively.
    _send_msg_tool = None
    if scout.tools and "send_message" in scout.tools._tools:
        _send_msg_tool = scout.tools._tools["send_message"]
        _send_msg_tool._feishu = feishu

    async def _run_scout() -> None:
        send_flag_token = send_message_fired.set(False)
        try:
            logger.info("router.scout_start", group_id=group.id, message=_text_for_scout[:50])
            reply = await scout.run(_text_for_scout, sender=msg.sender_name)
            if reply:
                if send_message_fired.get():
                    logger.info("router.scout_reply_suppressed_after_tool_send", group_id=group.id)
                else:
                    await feishu.send_text(msg.chat_id, reply)
                    logger.info("router.scout_reply_sent", group_id=group.id, reply_length=len(reply))
            elif _send_msg_tool and send_message_fired.get():
                # Scout already delivered the reply via send_message — no fallback needed.
                logger.info("router.scout_replied_via_tool", group_id=group.id)
            else:
                # Scout produced no text reply and didn't call send_message — send fallback.
                fallback_msg = (
                    "Sorry, I couldn't process that request. My capabilities include: answering questions, "
                    "querying data, and recording feedback. If needed, please contact the Keeper."
                )
                await feishu.send_text(msg.chat_id, fallback_msg)
                logger.info("router.scout_fallback", group_id=group.id)
            if scout_inbox_id is not None:
                async with session_factory() as _s:
                    await queries.mark_inbox_done(_s, scout_inbox_id)
        except Exception as exc:
            logger.error("router.scout_error", group_id=group.id, error=str(exc), exc_info=True)
            if scout_inbox_id is not None:
                async with session_factory() as _s:
                    await queries.mark_inbox_failed(_s, scout_inbox_id, f"{type(exc).__name__}: {exc}")
            # Send error message to user
            try:
                await feishu.send_text(
                    msg.chat_id,
                    "An error occurred while processing your request. Please try again later.",
                )
            except Exception:
                pass
        finally:
            send_message_fired.reset(send_flag_token)

    task = asyncio.create_task(_run_scout())
    _BACKGROUND_TASKS.add(task)
    task.add_done_callback(_BACKGROUND_TASKS.discard)
