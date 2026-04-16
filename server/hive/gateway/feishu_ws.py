"""Feishu WebSocket long-connection event dispatcher.

Receives events via lark-oapi's ``ws.Client`` and dispatches them to
the existing ``route_message()`` and card handler functions.  The WS
client runs in a daemon thread; async callbacks are scheduled on the
main asyncio event loop via ``run_coroutine_threadsafe``.
"""

from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import Awaitable, Callable, Coroutine
from concurrent.futures import Future as ConcurrentFuture
from typing import cast

import lark_oapi as lark
import structlog
from lark_oapi.api.im.v1 import P2ImMessageReceiveV1
from lark_oapi.event.callback.model.p2_card_action_trigger import (
    P2CardActionTrigger,
    P2CardActionTriggerResponse,
)

from hive.channels import InboundMessage
from hive.gateway.feishu import (
    _extract_text_from_post as _extract_text_from_post_impl,
)
from hive.gateway.feishu import (
    parse_feishu_inbound_payload,
)

logger = structlog.get_logger("hive.gateway.feishu_ws")

_extract_text_from_post = _extract_text_from_post_impl


class _NoopCancelable:
    """Fallback cancel handle used after tearing down lark's ExpiringCache."""

    def cancel(self) -> bool:
        return False


# ---------------------------------------------------------------------------
# Cross-WS message deduplication
# ---------------------------------------------------------------------------
# Both the global WS and per-project WS connections receive events for the
# same Feishu group.  Without dedup, each message is processed twice.
# We track recently seen message_ids in a module-level dict shared by ALL
# handle_message closures.  A threading.Lock is used because the WS SDK
# delivers events from daemon threads, not from the asyncio event loop.

_SEEN_MESSAGE_IDS: dict[str, float] = {}
_SEEN_TTL = 600.0  # seconds
_SEEN_LOCK = threading.Lock()


def _is_duplicate(msg: InboundMessage) -> bool:
    """Return True if this message was already seen within the TTL window.

    Uses ``message_id`` when available; falls back to a content-based key
    (chat_id + text prefix) so dedup still works when the SDK delivers an
    event with an empty message_id.
    """
    key = msg.message_id or f"{msg.chat_id}:{msg.text[:80]}"
    now = time.monotonic()
    with _SEEN_LOCK:
        # Evict stale entries (cheap: usually < 50 entries)
        stale = [k for k, ts in _SEEN_MESSAGE_IDS.items() if now - ts > _SEEN_TTL]
        for k in stale:
            del _SEEN_MESSAGE_IDS[k]
        if key in _SEEN_MESSAGE_IDS:
            return True
        _SEEN_MESSAGE_IDS[key] = now
        return False


def schedule_on_loop(
    coro: Awaitable,
    loop: asyncio.AbstractEventLoop,
) -> ConcurrentFuture[object] | None:
    """Schedule *coro* on *loop* from a sync thread.

    Returns the ``Future`` on success, or ``None`` if the loop is already
    closed (e.g. during server shutdown).  Never raises.
    """
    if loop.is_closed():
        close = getattr(coro, "close", None)
        if callable(close):
            close()
        logger.warning("feishu_ws.loop_closed_dropping_event")
        return None
    return asyncio.run_coroutine_threadsafe(cast(Coroutine[object, object, object], coro), loop)


# Lock protects patching ws_client_module.loop — must be held from the
# moment we replace the module-level loop until _connect() finishes
# scheduling all internal tasks on that loop.
_ws_module_lock = threading.Lock()


def _detach_expiring_cache_cron(client: lark.ws.Client | None) -> None:
    """Replace lark's cache cron with a no-op handle after shutdown.

    The upstream SDK's ``ExpiringCache.__del__`` always calls ``self._cron.cancel()``.
    If the task is still bound to a closed event loop, Python emits an
    unraisable ``RuntimeError: Event loop is closed`` during garbage collection.
    """
    if client is None:
        return

    cache = getattr(client, "_cache", None)
    cron = getattr(cache, "_cron", None)
    if cron is None:
        return

    if isinstance(cron, asyncio.Task) and not cron.done():
        cron.cancel()
    setattr(cache, "_cron", _NoopCancelable())


def _sdk_event_to_raw_payload(event: P2ImMessageReceiveV1) -> dict[str, object] | None:
    """Convert the SDK object into the raw mapping consumed by the provider adapter."""
    data = event.event
    if data is None:
        return None

    message = data.message
    sender = data.sender
    if message is None or sender is None:
        return None

    sender_id_obj = sender.sender_id
    sender_id_payload: dict[str, object] = {}
    if sender_id_obj is not None:
        sender_id_payload = {
            "user_id": getattr(sender_id_obj, "user_id", None),
            "open_id": getattr(sender_id_obj, "open_id", None),
            "union_id": getattr(sender_id_obj, "union_id", None),
        }

    sender_payload: dict[str, object] = {
        "sender_id": sender_id_payload,
    }
    sender_name = getattr(sender, "name", None)
    if isinstance(sender_name, str) and sender_name.strip():
        sender_payload["sender"] = {"name": sender_name}

    return {
        "event": {
            "message": {
                "message_id": message.message_id,
                "chat_id": message.chat_id,
                "chat_type": message.chat_type,
                "content": message.content,
                "message_type": message.message_type,
            },
            "sender": sender_payload,
        }
    }


def parse_sdk_event(event: P2ImMessageReceiveV1) -> InboundMessage | None:
    """Convert an SDK ``P2ImMessageReceiveV1`` into our ``FeishuMessage``.

    Returns ``None`` for events that don't carry a usable text message.

    Supports both ``text`` and ``post`` (rich text) message types.
    Other types (image, file, etc.) are logged and dropped.
    """
    raw_payload = _sdk_event_to_raw_payload(event)
    if raw_payload is None:
        return None
    try:
        return parse_feishu_inbound_payload(raw_payload)
    except ValueError as exc:
        payload_event = raw_payload.get("event", {})
        message_payload = payload_event.get("message", {}) if isinstance(payload_event, dict) else {}
        logger.debug(
            "feishu_ws.parse_dropped",
            error=str(exc),
            message_id=message_payload.get("message_id"),
            msg_type=message_payload.get("message_type"),
        )
        return None


def build_event_handler(
    encrypt_key: str,
    verification_token: str,
    on_message: Callable[[InboundMessage], Awaitable[None]],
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

    def _log_future_error(future: ConcurrentFuture[object]) -> None:
        """Log any exception from a coroutine scheduled via run_coroutine_threadsafe."""
        try:
            exc = future.exception()
            if exc is not None:
                logger.error(
                    "feishu_ws.coroutine_error",
                    error_type=type(exc).__name__,
                    error=str(exc),
                )
        except (asyncio.CancelledError, asyncio.InvalidStateError):
            pass

    def handle_message(event: P2ImMessageReceiveV1) -> None:
        msg = parse_sdk_event(event)
        if msg is None:
            return
        if _is_duplicate(msg):
            logger.debug(
                "feishu_ws.duplicate_skipped",
                message_id=msg.message_id,
            )
            return
        logger.info(
            "feishu_ws.message_received",
            message_id=msg.message_id,
            is_private=msg.is_private,
            sender_id=msg.sender_id[:16] if msg.sender_id else "",
            text_preview=msg.text[:40] if msg.text else "",
        )
        future = schedule_on_loop(on_message(msg), loop)
        if future is not None:
            future.add_done_callback(_log_future_error)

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
) -> lark.ws.Client | None:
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

        thread_loop = asyncio.SelectorEventLoop()
        asyncio.set_event_loop(thread_loop)
        client: lark.ws.Client | None = None
        connected = False

        try:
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
                setattr(client, "_openhive_thread_loop", thread_loop)
                setattr(client, "_openhive_thread", threading.current_thread())
                # Publish the client reference before blocking on _connect() so
                # callers receive it even if the connection takes a while.
                client_ref.append(client)
                client_ready.set()

                try:
                    thread_loop.run_until_complete(client._connect())
                    connected = True
                except Exception as exc:
                    logger.warning("feishu_ws.connect_error", error=str(exc))

            if not connected or client is None:
                return

            thread_loop.create_task(client._ping_loop())
            try:
                thread_loop.run_forever()
            finally:
                client._auto_reconnect = False
                try:
                    thread_loop.run_until_complete(client._disconnect())
                except Exception:
                    logger.debug("feishu_ws.disconnect_failed", exc_info=True)

                pending = [task for task in asyncio.all_tasks(thread_loop) if not task.done()]
                for task in pending:
                    task.cancel()
                if pending:
                    thread_loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
        finally:
            _detach_expiring_cache_cron(client)
            asyncio.set_event_loop(None)
            thread_loop.close()

    thread = threading.Thread(target=_run, name=f"feishu-ws-{app_id[:16]}", daemon=True)
    thread.start()
    # Wait briefly for the thread to construct the client (non-blocking on the
    # main thread beyond the 2 s handshake window).
    client_ready.wait(timeout=2)
    logger.info("feishu_ws.started")
    return client_ref[0] if client_ref else None


def stop_ws_client(client: lark.ws.Client | None) -> None:
    """Stop a client started by :func:`start_ws_client` and silence SDK GC noise."""
    if client is None:
        return

    loop = getattr(client, "_openhive_thread_loop", None)
    thread = getattr(client, "_openhive_thread", None)
    if isinstance(loop, asyncio.AbstractEventLoop) and not loop.is_closed():
        try:
            loop.call_soon_threadsafe(loop.stop)
        except RuntimeError:
            pass

    if isinstance(thread, threading.Thread) and thread.is_alive() and thread is not threading.current_thread():
        thread.join(timeout=2)

    _detach_expiring_cache_cron(client)
