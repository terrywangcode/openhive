"""Prompt-safe subprocess output summaries."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from hive.security.memory_sanitizer import MemorySanitizer

_DEFAULT_MAX_PREVIEW_CHARS = 800
_DEFAULT_EDGE_CHARS = 350
_REPLACEMENT_CHAR = "\ufffd"


@dataclass(frozen=True, slots=True)
class TextStreamSummary:
    """Line-oriented bounded summary for one stdout/stderr-like text stream."""

    name: str
    total_chars: int
    total_bytes: int
    line_count: int
    omitted_chars: int
    head: tuple[str, ...]
    tail: tuple[str, ...]
    truncated: bool

    def render(self) -> list[str]:
        lines = [
            f"[{self.name}: {self.total_chars} chars, {self.total_bytes} bytes, {self.line_count} lines]",
            *self.head,
        ]
        if self.truncated:
            lines.append(f"[{self.name}: omitted {self.omitted_chars} chars]")
        if self.tail:
            lines.append(f"[{self.name}: tail]")
            lines.extend(self.tail)
        return lines


@dataclass(frozen=True, slots=True)
class OutputStreamSummary:
    """Bounded, sanitized metadata for one stdout/stderr stream."""

    stream: Literal["stdout", "stderr"]
    size_chars: int
    size_bytes: int
    preview: str
    omitted_chars: int
    truncated: bool
    redacted: bool

    def as_metadata(self) -> dict[str, object]:
        return {
            "stream": self.stream,
            "size_chars": self.size_chars,
            "size_bytes": self.size_bytes,
            "preview": self.preview,
            "omitted_chars": self.omitted_chars,
            "truncated": self.truncated,
            "redacted": self.redacted,
        }

    def render(self) -> list[str]:
        lines = [f"[{self.stream}: {self.size_chars} chars, {self.size_bytes} bytes]"]
        if self.preview:
            lines.append(self.preview)
        if self.truncated:
            lines.append(f"[{self.stream}: omitted {self.omitted_chars} chars]")
        return lines


@dataclass(frozen=True, slots=True)
class CommandOutputSummary:
    """Bounded, sanitized metadata for a subprocess run."""

    run_id: str
    state: str
    exit_code: int | None
    stdout: OutputStreamSummary
    stderr: OutputStreamSummary
    artifact_ids: tuple[str, ...] = ()
    retrieval_hint: str = "Use the explicit command log retrieval path for full stdout/stderr."
    metadata: dict[str, str | int | bool] = field(default_factory=dict)

    def as_metadata(self) -> dict[str, object]:
        return {
            "run_id": self.run_id,
            "state": self.state,
            "exit_code": self.exit_code,
            "stdout": self.stdout.as_metadata(),
            "stderr": self.stderr.as_metadata(),
            "retrieval_hint": self.retrieval_hint,
        }

    def render(self) -> str:
        lines = [
            f"Command run {self.run_id} finished with state={self.state}, exit_code={self.exit_code}.",
            *self.stdout.render(),
        ]
        if self.stderr.size_chars:
            lines.extend(self.stderr.render())
        if self.artifact_ids:
            lines.append(f"Artifacts: {', '.join(self.artifact_ids)}")
        if self.retrieval_hint:
            lines.append(f"Retrieval hint: {self.retrieval_hint}")
        return "\n".join(lines)


def sanitize_output_text(value: str) -> str:
    """Return text safe to inject into logs or prompt summaries."""

    return value.replace("\x00", "\\0")


def decode_output_bytes(value: bytes) -> str:
    """Decode process output bytes without raising on invalid UTF-8."""

    return sanitize_output_text(value.decode("utf-8", errors="replace"))


def summarize_text_stream(
    name: str,
    text: str,
    *,
    max_inline_chars: int = 1200,
    max_inline_lines: int | None = None,
    head_lines: int = 12,
    tail_lines: int = 8,
) -> TextStreamSummary:
    """Build a line-oriented head/tail summary for one text stream."""

    sanitized = sanitize_output_text(text)
    lines = sanitized.splitlines()
    if len(sanitized) <= max_inline_chars and (max_inline_lines is None or len(lines) <= max_inline_lines):
        return TextStreamSummary(
            name=name,
            total_chars=len(sanitized),
            total_bytes=len(sanitized.encode("utf-8")),
            line_count=len(lines),
            omitted_chars=0,
            head=tuple(lines),
            tail=(),
            truncated=False,
        )

    head = tuple(lines[:head_lines])
    tail = tuple(lines[-tail_lines:]) if tail_lines > 0 and len(lines) > head_lines else ()
    visible_chars = sum(len(line) for line in head) + sum(len(line) for line in tail)
    visible_newlines = max(len(head) + len(tail) - 1, 0)
    omitted_chars = max(len(sanitized) - visible_chars - visible_newlines, 0)
    return TextStreamSummary(
        name=name,
        total_chars=len(sanitized),
        total_bytes=len(sanitized.encode("utf-8")),
        line_count=len(lines),
        omitted_chars=omitted_chars,
        head=head,
        tail=tail,
        truncated=True,
    )


def summarize_command_output(
    *,
    run_id: str,
    state: str,
    exit_code: int | None,
    stdout: str,
    stderr: str,
    max_inline_chars: int | None = None,
    max_inline_lines: int | None = None,
    max_preview_chars: int = _DEFAULT_MAX_PREVIEW_CHARS,
    edge_chars: int = _DEFAULT_EDGE_CHARS,
    artifact_ids: tuple[str, ...] = (),
    retrieval_hint: str | None = None,
) -> CommandOutputSummary:
    """Return bounded, secret-sanitized stdout/stderr metadata."""

    effective_max_preview_chars = max_inline_chars if max_inline_chars is not None else max_preview_chars
    summary = CommandOutputSummary(
        run_id=run_id,
        state=state,
        exit_code=exit_code,
        stdout=_summarize_stream(
            stream="stdout",
            text=stdout,
            max_preview_chars=effective_max_preview_chars,
            edge_chars=edge_chars,
        ),
        stderr=_summarize_stream(
            stream="stderr",
            text=stderr,
            max_preview_chars=effective_max_preview_chars,
            edge_chars=edge_chars,
        ),
        artifact_ids=artifact_ids,
        retrieval_hint=retrieval_hint or "Use the explicit command log retrieval path for full stdout/stderr.",
        metadata={
            "stdout_chars": len(sanitize_output_text(stdout)),
            "stderr_chars": len(sanitize_output_text(stderr)),
            "artifact_count": len(artifact_ids),
            "max_inline_lines": max_inline_lines or 0,
        },
    )
    return summary


def _summarize_stream(
    *,
    stream: Literal["stdout", "stderr"],
    text: str,
    max_preview_chars: int,
    edge_chars: int,
) -> OutputStreamSummary:
    if max_preview_chars < 0:
        raise ValueError("max_preview_chars must be non-negative.")
    if edge_chars < 0:
        raise ValueError("edge_chars must be non-negative.")

    normalized = _normalize_text(text)
    sanitized = MemorySanitizer().sanitize(normalized)
    truncated = len(sanitized) > max_preview_chars
    if not truncated:
        preview = sanitized
        omitted_chars = 0
    else:
        effective_edge_chars = min(edge_chars, max_preview_chars // 2)
        if effective_edge_chars == 0:
            preview = ""
            omitted_chars = len(sanitized)
        else:
            head = sanitized[:effective_edge_chars]
            tail = sanitized[-effective_edge_chars:]
            omitted_chars = max(len(sanitized) - (effective_edge_chars * 2), 0)
            preview = f"{head}\n...[omitted {omitted_chars} chars]...\n{tail}"

    return OutputStreamSummary(
        stream=stream,
        size_chars=len(normalized),
        size_bytes=len(normalized.encode("utf-8")),
        preview=preview,
        omitted_chars=omitted_chars,
        truncated=truncated,
        redacted=sanitized != normalized,
    )


def _normalize_text(text: str) -> str:
    encoded = text.encode("utf-8", errors="replace")
    normalized = encoded.decode("utf-8", errors="replace")
    return normalized.replace("\x00", _REPLACEMENT_CHAR)
