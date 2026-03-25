"""Feishu WebSocket long-connection event dispatcher.

Receives events via lark-oapi's ``ws.Client`` and dispatches them to
the existing ``route_message()`` and card handler functions.  The WS
client runs in a daemon thread; async callbacks are scheduled on the
main asyncio event loop via ``run_coroutine_threadsafe``.
"""

from __future__ import annotations

import asyncio
import json
import threading
from collections.abc import Awaitable, Callable

import lark_oapi as lark
import structlog
from lark_oapi.api.im.v1 import P2ImMessageReceiveV1
from lark_oapi.event.callback.model.p2_card_action_trigger import (
    P2CardActionTrigger,
    P2CardActionTriggerResponse,
)

from hive.gateway.feishu import FeishuMessage

logger = structlog.get_logger("hive.gateway.feishu_ws")


def parse_sdk_event(event: P2ImMessageReceiveV1) -> FeishuMessage | None:
    """Convert an SDK ``P2ImMessageReceiveV1`` into our ``FeishuMessage``.

    Returns ``None`` for events that don't carry a usable text message.
    """
    data = event.event
    if data is None:
        return None

    message = data.message
    sender = data.sender
    if message is None or sender is None:
        return None

    # Parse content JSON — Feishu sends content as a JSON string
    try:
        content = json.loads(message.content or "{}")
        text = content.get("text", "").strip()
    except (json.JSONDecodeError, AttributeError):
        text = ""

    if not text:
        return None

    chat_type = message.chat_type or ""
    is_private = chat_type == "p2p"

    sender_id_obj = sender.sender_id
    sender_id = ""
    if sender_id_obj is not None:
        sender_id = getattr(sender_id_obj, "user_id", "") or ""

    return FeishuMessage(
        message_id=message.message_id or "",
        chat_id=message.chat_id or "",
        sender_id=sender_id,
        sender_name=sender_id,
        text=text,
        is_private=is_private,
        raw={},
    )


def build_event_handler(
    encrypt_key: str,
    verification_token: str,
    on_message: Callable[[FeishuMessage], Awaitable[None]],
    on_card_action: Callable[[dict, str], Awaitable[None]],
    loop: asyncio.AbstractEventLoop,
) -> lark.EventDispatcherHandler:
    """Build an SDK ``EventDispatcherHandler`` wired to our business logic.

    Parameters
    ----------
    encrypt_key:
        Feishu app encrypt key (used for signature verification in webhook
        mode; the SDK also accepts it for WS handshake validation).
    verification_token:
        Feishu app verification token.
    on_message:
        Async callback invoked for each incoming user message.
        Signature: ``async def on_message(msg: FeishuMessage) -> None``.
    on_card_action:
        Async callback invoked for card button clicks.
        Signature: ``async def on_card_action(action_value: dict, operator_id: str) -> None``.
    loop:
        The asyncio event loop on which to schedule async callbacks.
    """

    def handle_message(event: P2ImMessageReceiveV1) -> None:
        msg = parse_sdk_event(event)
        if msg is not None:
            asyncio.run_coroutine_threadsafe(on_message(msg), loop)

    def handle_card_action(event: P2CardActionTrigger) -> P2CardActionTriggerResponse:
        action_value: dict = {}
        operator_id = ""

        if event.event is not None:
            action = event.event.action
            if action is not None and action.value is not None:
                action_value = action.value

            operator = event.event.operator
            if operator is not None:
                operator_id = operator.open_id or ""

        if action_value:
            asyncio.run_coroutine_threadsafe(
                on_card_action(action_value, operator_id), loop,
            )

        return P2CardActionTriggerResponse()

    handler = (
        lark.EventDispatcherHandler.builder(encrypt_key, verification_token)
        .register_p2_im_message_receive_v1(handle_message)
        .register_p2_card_action_trigger(handle_card_action)
        .build()
    )
    return handler


def start_ws_client(
    app_id: str,
    app_secret: str,
    handler: lark.EventDispatcherHandler,
) -> lark.ws.Client:
    """Create and start the Feishu WebSocket client in a daemon thread.

    The ``ws.Client.start()`` call is blocking, so it runs in a background
    thread.  Each thread gets its own asyncio event loop to avoid conflicts
    with uvloop (uvicorn's default loop) which raises ``RuntimeError: this
    event loop is already running`` if ``run_until_complete`` is called from
    a thread sharing the main loop.
    """
    client = lark.ws.Client(
        app_id=app_id,
        app_secret=app_secret,
        event_handler=handler,
        log_level=lark.LogLevel.INFO,
        auto_reconnect=True,
    )

    def _run() -> None:
        # Force a standard asyncio event loop — uvloop (used by uvicorn)
        # doesn't support run_until_complete from background threads.
        loop = asyncio.SelectorEventLoop()
        asyncio.set_event_loop(loop)
        client.start()

    thread = threading.Thread(target=_run, name=f"feishu-ws-{app_id[:16]}", daemon=True)
    thread.start()
    logger.info("feishu_ws.started")
    return client
