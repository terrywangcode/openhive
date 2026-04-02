"""Deterministic microcompaction for bulky tool outputs."""

from __future__ import annotations

import re

from hive.agent.tools.orchestration import ToolArtifactClass, ToolExecutionEnvelope

_REFERENCE_LINE_RE = re.compile(
    r"(/[\w./-]+|https?://\S+|\b[a-f0-9]{7,40}\b|\b[A-Z]{2,}-\d+\b)",
    re.IGNORECASE,
)

_COMPACTABLE_ARTIFACT_CLASSES = {
    ToolArtifactClass.TEXT_BLOB,
    ToolArtifactClass.SEARCH_RESULT,
    ToolArtifactClass.FILE_READ,
    ToolArtifactClass.STRUCTURED_QUERY,
}


def microcompact_tool_results(
    envelopes: list[ToolExecutionEnvelope],
    *,
    max_chars: int = 1200,
    max_lines: int = 40,
) -> list[ToolExecutionEnvelope]:
    """Shrink bulky non-error tool text while preserving stable references."""
    compacted: list[ToolExecutionEnvelope] = []
    for envelope in envelopes:
        content = envelope.content
        lines = content.splitlines()
        if (
            envelope.is_error
            or envelope.artifact_class not in _COMPACTABLE_ARTIFACT_CLASSES
            or (len(content) <= max_chars and len(lines) <= max_lines)
        ):
            compacted.append(envelope)
            continue

        head = lines[:12]
        tail = lines[-8:] if len(lines) > 12 else []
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
            f"[Tool output compacted from {len(content)} chars across {len(lines)} lines.]",
            *head,
        ]
        if deduped_references:
            summary_lines.append("[Reference lines preserved]")
            summary_lines.extend(deduped_references)
        if tail:
            summary_lines.append("[Tail]")
            summary_lines.extend(tail)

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
                },
            )
        )
    return compacted
