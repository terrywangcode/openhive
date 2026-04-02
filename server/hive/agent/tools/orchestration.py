"""Conservative orchestration primitives for ToolRegistry."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from hive.agent.tools.base import Tool

BatchMode = Literal["concurrent", "exclusive"]
ProgressStage = Literal["queued", "running", "completed", "failed"]


@dataclass(slots=True)
class ToolProgressEvent:
    tool_use_id: str
    tool_name: str
    stage: ProgressStage
    message: str | None = None


@dataclass(slots=True)
class ToolExecutionEnvelope:
    tool_use_id: str
    tool_name: str
    content: str
    is_error: bool = False
    metadata: dict[str, str | int | float | bool] = field(default_factory=dict)

    def to_message(self) -> dict:
        message = {
            "role": "tool",
            "tool_use_id": self.tool_use_id,
            "content": self.content,
        }
        if self.is_error:
            message["is_error"] = True
        return message


@dataclass(slots=True)
class PreparedToolCall:
    call: object
    tool: Tool


@dataclass(slots=True)
class ToolExecutionBatch:
    mode: BatchMode
    calls: list[PreparedToolCall]


def tool_is_concurrency_safe(tool: Tool | object, arguments: dict) -> bool:
    checker = getattr(type(tool), "is_concurrency_safe", None)
    if callable(checker):
        return bool(checker(arguments))
    checker = getattr(tool, "is_concurrency_safe", None)
    if callable(checker):
        return bool(checker(arguments))
    return False


def tool_interrupt_behavior(tool: Tool | object) -> str:
    getter = getattr(type(tool), "interrupt_behavior", None)
    if callable(getter):
        return str(getter())
    getter = getattr(tool, "interrupt_behavior", None)
    if callable(getter):
        return str(getter())
    return "block"


def partition_tool_calls(
    prepared_calls: list[PreparedToolCall],
) -> list[ToolExecutionBatch]:
    """Partition calls into contiguous concurrent-safe and exclusive batches."""
    batches: list[ToolExecutionBatch] = []
    concurrent_buffer: list[PreparedToolCall] = []

    for prepared in prepared_calls:
        if tool_is_concurrency_safe(prepared.tool, prepared.call.arguments):
            concurrent_buffer.append(prepared)
            continue

        if concurrent_buffer:
            batches.append(ToolExecutionBatch(mode="concurrent", calls=concurrent_buffer))
            concurrent_buffer = []
        batches.append(ToolExecutionBatch(mode="exclusive", calls=[prepared]))

    if concurrent_buffer:
        batches.append(ToolExecutionBatch(mode="concurrent", calls=concurrent_buffer))

    return batches
