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
from typing import TYPE_CHECKING

import structlog

from hive.agent.config import build_keeper_config, build_scout_config
from hive.config import load_group_config, load_project_config
from hive.db import queries

if TYPE_CHECKING:
    from hive.gateway.auth import AuthChecker
    from hive.gateway.bot import GatewayBot
    from hive.gateway.feishu import FeishuClient, FeishuMessage
    from hive.pool.base import AgentPool

logger = structlog.get_logger("hive.gateway.router")

_UNAUTHORIZED_MSG = (
    "你好，Hive 平台目前仅对授权用户开放。\n\n"
    "如果你有邀请码，请回复：邀请码 XXXX\n"
    "如果没有，请联系平台管理员获取权限。"
)


async def route_message(
    msg: FeishuMessage,
    pool: AgentPool,
    gateway_bot: GatewayBot,
    auth: AuthChecker,
    feishu: FeishuClient,
    session_factory,
    workspace=None,
) -> None:
    """Dispatch *msg* to the appropriate agent or bot handler.

    Private messages are subject to authorisation checks.
    Group messages are routed to the registered Scout (if any), otherwise silently dropped.
    """
    if msg.is_private:
        await _route_private(
            msg, pool, gateway_bot, auth, feishu, session_factory, workspace
        )
    else:
        await _route_group(msg, pool, session_factory, workspace)


async def _route_private(
    msg: FeishuMessage,
    pool: AgentPool,
    gateway_bot: GatewayBot,
    auth: AuthChecker,
    feishu: FeishuClient,
    session_factory,
    workspace,
) -> None:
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
        project_config = load_project_config(project.id, workspace=workspace)
        config = build_keeper_config(project.id, project_config)
        keeper = await pool.get_or_create(config)

        async def _run_keeper() -> None:
            try:
                reply = await keeper.run(msg.text, sender=msg.sender_name)
                if reply:
                    await feishu.send_text(msg.chat_id, reply)
            except Exception as exc:
                logger.error("router.keeper_error", project_id=project.id, error=str(exc))
                try:
                    await feishu.send_text(
                        msg.chat_id,
                        f"Keeper encountered an error: {type(exc).__name__}. "
                        "Please check the server logs.",
                    )
                except Exception:
                    pass

        asyncio.create_task(_run_keeper())
    else:
        # No project yet → GatewayBot handles project creation / help
        await gateway_bot.handle(msg)


async def _route_group(
    msg: FeishuMessage,
    pool: AgentPool,
    session_factory,
    workspace,
) -> None:
    async with session_factory() as session:
        group = await queries.get_group_by_chat_id(session, msg.chat_id)

    if group is None:
        # Unregistered group — silently ignore
        return

    group_config = load_group_config(group.project_id, group.id, workspace=workspace)
    config = build_scout_config(group.project_id, group.id, group_config)
    scout = await pool.get_or_create(config)

    async def _run_scout() -> None:
        try:
            await scout.run(msg.text, sender=msg.sender_name)
        except Exception as exc:
            logger.error("router.scout_error", group_id=group.id, error=str(exc))

    asyncio.create_task(_run_scout())
