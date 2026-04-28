"""Deterministic microcompaction for bulky tool outputs."""

from __future__ import annotations

import re

from hive.agent.runtime_policy import RuntimePolicy, ToolRuntimePolicy, build_runtime_policy
from hive.agent.tools.orchestration import ToolExecutionEnvelope
from hive.runtime.command_output import summarize_text_stream

_REFERENCE_LINE_RE = re.compile(
    r"(/[\w./-]+|https?://\S+|\b[a-f0-9]{7,40}\b|\b[A-Z]{2,}-\d+\b)",
    re.IGNORECASE,
)

def microcompact_tool_results(
    envelopes: list[ToolExecutionEnvelope],
    *,
    policy: ToolRuntimePolicy | RuntimePolicy | None = None,
    max_chars: int | None = None,
    max_lines: int | None = None,
) -> list[ToolExecutionEnvelope]:
    """Shrink bulky non-error tool text while preserving stable references."""
    tool_policy: ToolRuntimePolicy
    if isinstance(policy, RuntimePolicy):
        tool_policy = policy.tools
    elif isinstance(policy, ToolRuntimePolicy):
        tool_policy = policy
    else:
        tool_policy = build_runtime_policy().tools
    effective_max_chars = max_chars or tool_policy.microcompact_max_chars
    effective_max_lines = max_lines or tool_policy.microcompact_max_lines

    compacted: list[ToolExecutionEnvelope] = []
    for envelope in envelopes:
        content = envelope.content
        lines = content.splitlines()
        if (
            envelope.is_error
            or envelope.artifact_class not in tool_policy.microcompact_artifact_classes
            or (len(content) <= effective_max_chars and len(lines) <= effective_max_lines)
        ):
            compacted.append(envelope)
            continue

        stream_summary = summarize_text_stream(
            "tool_output",
            content,
            max_inline_chars=effective_max_chars,
            max_inline_lines=effective_max_lines,
            head_lines=12,
            tail_lines=8,
        )
        references = [line for line in lines if _REFERENCE_LINE_RE.search(line)]

        deduped_references: list[str] = []
        seen: set[str] = set()
        for line in references:
            if line in seen:
                continue
            seen.add(line)
            deduped_references.append(line)
            if len(deduped_references) >= 8:
                break

        summary_lines = [
            (
                "[Tool output compacted from "
                f"{stream_summary.total_chars} chars/{stream_summary.total_bytes} bytes "
                f"across {stream_summary.line_count} lines; "
                f"omitted {stream_summary.omitted_chars} chars.]"
            ),
            *stream_summary.head,
        ]
        if deduped_references:
            summary_lines.append("[Reference lines preserved]")
            summary_lines.extend(deduped_references)
        if stream_summary.tail:
            summary_lines.append("[Tail]")
            summary_lines.extend(stream_summary.tail)

        compacted.append(
            ToolExecutionEnvelope(
                tool_use_id=envelope.tool_use_id,
                tool_name=envelope.tool_name,
                content="\n".join(summary_lines),
                is_error=False,
                artifact_class=envelope.artifact_class,
                raw_size_chars=envelope.raw_size_chars or len(content),
                compacted=True,
                metadata={
                    **envelope.metadata,
                    "microcompacted": True,
                    "artifact_class": envelope.artifact_class.value,
                    "original_chars": len(content),
                    "original_lines": len(lines),
                    "omitted_chars": stream_summary.omitted_chars,
                    "total_bytes": stream_summary.total_bytes,
                },
            )
        )
    return compacted
