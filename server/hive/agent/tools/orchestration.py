"""Conservative orchestration primitives for ToolRegistry."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Literal

from hive.agent.providers.base import ToolCall
from hive.agent.tools.base import Tool

BatchMode = Literal["concurrent", "exclusive"]
ProgressStage = Literal["queued", "running", "completed", "failed"]


class ToolArtifactClass(StrEnum):
    TEXT_BLOB = "text_blob"
    SEARCH_RESULT = "search_result"
    FILE_READ = "file_read"
    STRUCTURED_QUERY = "structured_query"
    ERROR = "error"


@dataclass(slots=True)
class ToolProgressEvent:
    tool_use_id: str
    tool_name: str
    stage: ProgressStage
    message: str | None = None
    metadata: dict[str, object] = field(default_factory=dict)


@dataclass(slots=True)
class ToolExecutionEnvelope:
    tool_use_id: str
    tool_name: str
    content: str
    is_error: bool = False
    artifact_class: ToolArtifactClass = ToolArtifactClass.TEXT_BLOB
    raw_size_chars: int = 0
    compacted: bool = False
    metadata: dict[str, str | int | float | bool] = field(default_factory=dict)

    def to_message(self) -> dict[str, object]:
        message: dict[str, object] = {
            "role": "tool",
            "tool_use_id": self.tool_use_id,
            "content": self.content,
        }
        if self.is_error:
            message["is_error"] = True
        return message


@dataclass(slots=True)
class PreparedToolCall:
    call: ToolCall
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


def classify_tool_artifact(tool_name: str, content: str, *, is_error: bool = False) -> ToolArtifactClass:
    """Assign a conservative artifact class for tool-output retention policy."""
    if is_error:
        return ToolArtifactClass.ERROR

    lowered_tool_name = tool_name.lower()
    lowered_content = content.lower()
    if any(marker in lowered_tool_name for marker in ("read", "open_file", "cat_file", "view_file")):
        return ToolArtifactClass.FILE_READ
    if any(marker in lowered_tool_name for marker in ("search", "grep", "rg", "find")):
        return ToolArtifactClass.SEARCH_RESULT
    if any(marker in lowered_tool_name for marker in ("query", "sql", "metrics", "list_")):
        return ToolArtifactClass.STRUCTURED_QUERY
    if "http://" in lowered_content or "https://" in lowered_content:
        return ToolArtifactClass.SEARCH_RESULT
    return ToolArtifactClass.TEXT_BLOB
