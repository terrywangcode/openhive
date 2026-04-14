"""Typed runtime hook bus for prompt, compaction, tool, and response phases."""

from __future__ import annotations

import inspect
from collections import defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

import structlog

logger = structlog.get_logger("hive.agent.hooks")

HookName = Literal[
    "before_prompt_assemble",
    "after_prompt_assemble",
    "before_context_compaction",
    "after_context_compaction",
    "before_tool_call",
    "after_tool_call",
    "before_response_emit",
]
HookFailureMode = Literal["fail_open", "fail_closed"]


class HookDispatchError(RuntimeError):
    """Raised when a fail-closed hook callback fails."""


@dataclass(frozen=True, slots=True)
class HookContext:
    project_id: str
    agent_id: str
    trace_id: str
    run_id: str


@dataclass(frozen=True, slots=True)
class PromptHookPayload:
    context: HookContext
    input_preview: str
    sender: str | None
    role: str
    system_layer_names: tuple[str, ...] = ()
    message_count: int = 0
    auto_recall_fired: bool = False


@dataclass(frozen=True, slots=True)
class CompactionHookPayload:
    context: HookContext
    before_count: int
    after_count: int
    usage_ratio: float
    split_strategy: str
    chunk_count: int
    fallback_used: bool
    fallback_chunk_count: int
    old_message_count: int
    recent_message_count: int
    old_dialogue_count: int
    old_tool_result_count: int


@dataclass(frozen=True, slots=True)
class ToolHookPayload:
    context: HookContext
    tool_use_id: str
    tool_name: str
    arguments_preview: str
    duration_ms: int | None = None
    result_preview: str | None = None
    is_error: bool | None = None


@dataclass(frozen=True, slots=True)
class ResponseHookPayload:
    context: HookContext
    turn: int
    text_preview: str
    has_tool_calls: bool
    stop_reason: str | None


@dataclass(frozen=True, slots=True)
class HookDispatchResult:
    hook_name: HookName
    callback_count: int
    failure_count: int
    failure_mode: HookFailureMode

    def to_payload(self) -> dict[str, object]:
        return asdict(self)


HookCallback = Callable[[Any], Awaitable[None] | None]


@dataclass(slots=True)
class _HookRegistration:
    callback: HookCallback
    failure_mode: HookFailureMode = "fail_open"
    name: str = "anonymous"


@dataclass(slots=True)
class HookManager:
    """Runtime-owned bounded hook bus with explicit failure modes."""

    _registrations: dict[HookName, list[_HookRegistration]] = field(default_factory=lambda: defaultdict(list))

    def register(
        self,
        hook_name: HookName,
        callback: HookCallback,
        *,
        failure_mode: HookFailureMode = "fail_open",
        name: str | None = None,
    ) -> None:
        self._registrations[hook_name].append(
            _HookRegistration(
                callback=callback,
                failure_mode=failure_mode,
                name=name or getattr(callback, "__name__", "anonymous"),
            )
        )

    async def emit(self, hook_name: HookName, payload: Any) -> HookDispatchResult:
        registrations = self._registrations.get(hook_name, [])
        failure_count = 0
        effective_mode: HookFailureMode = "fail_open"

        for registration in registrations:
            effective_mode = registration.failure_mode
            try:
                maybe_awaitable = registration.callback(payload)
                if inspect.isawaitable(maybe_awaitable):
                    await maybe_awaitable
            except Exception as exc:
                failure_count += 1
                logger.warning(
                    "hook.dispatch_failed",
                    hook_name=hook_name,
                    callback=registration.name,
                    failure_mode=registration.failure_mode,
                    error=str(exc),
                )
                if registration.failure_mode == "fail_closed":
                    raise HookDispatchError(
                        f"Hook {hook_name!r} failed in fail-closed mode: {registration.name}"
                    ) from exc

        return HookDispatchResult(
            hook_name=hook_name,
            callback_count=len(registrations),
            failure_count=failure_count,
            failure_mode=effective_mode,
        )
