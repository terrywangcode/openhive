"""DingTalk Stream Mode event dispatcher."""

# pyright: reportMissingImports=false

from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import Callable, Coroutine, Mapping
from concurrent.futures import Future as ConcurrentFuture
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

import structlog

from hive.channels import InboundMessage
from hive.gateway.dingtalk import DingTalkIMAdapter

try:  # pragma: no cover - exercised via runtime or patched in tests
    import dingtalk_stream
except ImportError:  # pragma: no cover - depends on optional runtime dependency
    dingtalk_stream = None

logger = structlog.get_logger("hive.gateway.dingtalk_ws")

_SEEN_MESSAGE_IDS: dict[str, float] = {}
_SEEN_TTL_SECONDS = 600.0
_SEEN_LOCK = threading.Lock()

_ACK_OK = 0 if dingtalk_stream is None else dingtalk_stream.AckMessage.STATUS_OK
_ACK_ERROR = 1 if dingtalk_stream is None else dingtalk_stream.AckMessage.STATUS_SYSTEM_EXCEPTION
if TYPE_CHECKING:
    class _ChatbotHandlerBase:
        async def process(self, callback: object) -> tuple[int, str]: ...
else:
    if dingtalk_stream is None:
        class _ChatbotHandlerBase:
            pass
    else:
        _ChatbotHandlerBase = dingtalk_stream.ChatbotHandler


def _is_duplicate(message_id: str) -> bool:
    now = time.monotonic()
    with _SEEN_LOCK:
        stale = [key for key, ts in _SEEN_MESSAGE_IDS.items() if now - ts > _SEEN_TTL_SECONDS]
        for key in stale:
            del _SEEN_MESSAGE_IDS[key]
        if message_id in _SEEN_MESSAGE_IDS:
            return True
        _SEEN_MESSAGE_IDS[message_id] = now
        return False


def schedule_on_loop(
    coro: Coroutine[object, object, None],
    loop: asyncio.AbstractEventLoop,
) -> ConcurrentFuture[None] | None:
    """Schedule *coro* on the main loop from the SDK thread."""
    if loop.is_closed():
        close = getattr(coro, "close", None)
        if callable(close):
            close()
        logger.warning("dingtalk_ws.loop_closed_dropping_event")
        return None
    return asyncio.run_coroutine_threadsafe(cast(Coroutine[object, object, None], coro), loop)


class DingTalkStreamHandler(_ChatbotHandlerBase):  # pyright: ignore[reportGeneralTypeIssues]
    """Parse DingTalk callbacks and hand them off to the main asyncio loop."""

    def __init__(
        self,
        *,
        adapter: DingTalkIMAdapter,
        loop: asyncio.AbstractEventLoop,
        on_message: Callable[[InboundMessage], Coroutine[object, object, None]],
        require_mention: bool = False,
    ) -> None:
        super().__init__()
        self._adapter = adapter
        self._loop = loop
        self._on_message = on_message
        self._require_mention = require_mention

    async def process(self, callback) -> tuple[int, str]:
        data = getattr(callback, "data", None)
        if not isinstance(data, Mapping):
            logger.info("dingtalk_ws.callback_ignored", reason="missing_mapping_payload")
            return _ACK_OK, "ok"

        message_id = str(data.get("msgId") or data.get("message_id") or "").strip()
        if message_id and _is_duplicate(message_id):
            logger.debug("dingtalk_ws.duplicate_skipped", message_id=message_id)
            return _ACK_OK, "ok"

        try:
            message = await self._adapter.parse_inbound(data)
        except ValueError as exc:
            logger.info("dingtalk_ws.parse_dropped", error=str(exc), message_id=message_id or None)
            return _ACK_OK, "ok"

        if self._require_mention and not message.is_private and not bool(message.raw_payload.get("mentions_bot")):
            logger.debug(
                "dingtalk_ws.group_without_mention_skipped",
                conversation_id=message.conversation_id,
                message_id=message.message_id,
            )
            return _ACK_OK, "ok"

        future = schedule_on_loop(self._on_message(message), self._loop)
        if future is not None:
            future.add_done_callback(_log_future_result)

        logger.info(
            "dingtalk_ws.message_received",
            provider=message.provider,
            conversation_id=message.conversation_id,
            message_id=message.message_id,
            is_private=message.is_private,
        )
        return _ACK_OK, "ok"


def _log_future_result(future: ConcurrentFuture[None]) -> None:
    try:
        exc = future.exception()
    except (asyncio.CancelledError, asyncio.InvalidStateError):
        return
    if exc is not None:
        logger.error(
            "dingtalk_ws.coroutine_error",
            error_type=type(exc).__name__,
            error=str(exc),
        )


def build_event_handler(
    *,
    adapter: DingTalkIMAdapter,
    on_message: Callable[[InboundMessage], Coroutine[object, object, None]],
    loop: asyncio.AbstractEventLoop,
    require_mention: bool = False,
) -> DingTalkStreamHandler:
    return DingTalkStreamHandler(
        adapter=adapter,
        loop=loop,
        on_message=on_message,
        require_mention=require_mention,
    )


@dataclass
class DingTalkWSClientHandle:
    client: object
    stop_event: threading.Event
    thread: threading.Thread


async def _run_stream_loop(
    client: object,
    stop_event: threading.Event,
) -> None:
    start = getattr(client, "start", None)
    if not callable(start):
        raise RuntimeError("DingTalk Stream client does not expose start().")

    start_result = start()
    if not asyncio.iscoroutine(start_result):
        raise RuntimeError("DingTalk Stream client start() did not return a coroutine.")
    main_task = asyncio.create_task(start_result)

    async def _watch_for_shutdown() -> None:
        while not stop_event.is_set():
            await asyncio.sleep(0.2)
        websocket = getattr(client, "websocket", None)
        if websocket is not None:
            close = getattr(websocket, "close", None)
            if callable(close):
                try:
                    close_result = close()
                    if asyncio.iscoroutine(close_result):
                        await close_result
                except Exception:
                    logger.debug("dingtalk_ws.websocket_close_failed", exc_info=True)
        if not main_task.done():
            main_task.cancel()

    watcher = asyncio.create_task(_watch_for_shutdown())
    try:
        await main_task
    except asyncio.CancelledError:
        pass
    finally:
        watcher.cancel()
        try:
            await watcher
        except asyncio.CancelledError:
            pass


def start_ws_client(
    *,
    client_id: str,
    client_secret: str,
    handler: DingTalkStreamHandler,
) -> DingTalkWSClientHandle:
    if dingtalk_stream is None:
        raise RuntimeError("dingtalk-stream is not installed.")

    credential = dingtalk_stream.Credential(client_id, client_secret)
    client = dingtalk_stream.DingTalkStreamClient(credential)
    register_callback_handler = cast(
        Callable[[object, object], object],
        getattr(client, "register_callback_handler"),
    )
    register_callback_handler(dingtalk_stream.ChatbotMessage.TOPIC, handler)

    stop_event = threading.Event()

    def _run() -> None:
        asyncio.run(_run_stream_loop(client, stop_event))

    thread = threading.Thread(target=_run, name=f"dingtalk-stream-{client_id[:16]}", daemon=True)
    thread.start()
    logger.info("dingtalk_ws.started")
    return DingTalkWSClientHandle(client=client, stop_event=stop_event, thread=thread)


def stop_ws_client(handle: DingTalkWSClientHandle | None) -> None:
    if handle is None:
        return
    handle.stop_event.set()
    handle.thread.join(timeout=4.0)
    logger.info("dingtalk_ws.stopped")
