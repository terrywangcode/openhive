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


def schedule_on_loop(
    coro: Awaitable,
    loop: asyncio.AbstractEventLoop,
) -> asyncio.Future | None:
    """Schedule *coro* on *loop* from a sync thread.

    Returns the ``Future`` on success, or ``None`` if the loop is already
    closed (e.g. during server shutdown).  Never raises.
    """
    if loop.is_closed():
        logger.warning("feishu_ws.loop_closed_dropping_event")
        return None
    return asyncio.run_coroutine_threadsafe(coro, loop)

# Lock protects patching ws_client_module.loop — must be held from the
# moment we replace the module-level loop until _connect() finishes
# scheduling all internal tasks on that loop.
_ws_module_lock = threading.Lock()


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
            schedule_on_loop(on_message(msg), loop)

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
            schedule_on_loop(on_card_action(action_value, operator_id), loop)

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
) -> "lark.ws.Client | None":
    """Create and start the Feishu WebSocket client in a daemon thread.

    Both the ``lark.ws.Client`` and its event loop are created inside the
    thread to avoid two uvloop pitfalls:

    1. The lark-oapi ``ws.client`` module captures the asyncio event loop
       at import time in a module-level variable.  Under uvicorn (uvloop),
       that is the main running loop, and calling ``run_until_complete``
       from a thread raises ``RuntimeError: this event loop is already
       running``.
    2. Internal asyncio primitives (Lock, ExpiringCache tasks) are bound to
       the loop that was current when the ``Client`` was instantiated.  If
       the Client is created on the main loop but run on a different loop,
       the SDK raises ``Future attached to a different loop``.

    Fix: create a ``SelectorEventLoop`` per thread, set it as current
    **before** constructing the Client, then drive the coroutines directly.

    Returns the ``lark.ws.Client`` instance so callers can stop it later,
    or ``None`` if the thread failed to construct a client within the
    handshake timeout (2 s).
    """
    client_ref: list[lark.ws.Client] = []
    client_ready = threading.Event()

    def _run() -> None:
        from lark_oapi.ws import client as ws_mod
        from lark_oapi.ws.client import _select

        thread_loop = asyncio.SelectorEventLoop()
        asyncio.set_event_loop(thread_loop)

        # Hold the lock while we patch the module-level ``loop`` and run
        # ``_connect()``.  The SDK's ``_connect()`` calls
        # ``loop.create_task(self._receive_message_loop())`` using the
        # module-level variable, so it MUST point to our thread_loop for
        # the entire duration of ``_connect()``.
        with _ws_module_lock:
            ws_mod.loop = thread_loop

            client = lark.ws.Client(
                app_id=app_id,
                app_secret=app_secret,
                event_handler=handler,
                log_level=lark.LogLevel.INFO,
                auto_reconnect=True,
            )
            # Publish the client reference before blocking on _connect() so
            # callers receive it even if the connection takes a while.
            client_ref.append(client)
            client_ready.set()

            try:
                thread_loop.run_until_complete(client._connect())
            except Exception as exc:
                logger.warning("feishu_ws.connect_error", error=str(exc))
                try:
                    thread_loop.run_until_complete(client._disconnect())
                except Exception:
                    pass
                return

        thread_loop.create_task(client._ping_loop())
        thread_loop.run_until_complete(_select())

    thread = threading.Thread(target=_run, name=f"feishu-ws-{app_id[:16]}", daemon=True)
    thread.start()
    # Wait briefly for the thread to construct the client (non-blocking on the
    # main thread beyond the 2 s handshake window).
    client_ready.wait(timeout=2)
    logger.info("feishu_ws.started")
    return client_ref[0] if client_ref else None
