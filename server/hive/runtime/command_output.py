"""Prompt-safe subprocess output summaries."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from hive.security.memory_sanitizer import MemorySanitizer

_DEFAULT_MAX_PREVIEW_CHARS = 800
_DEFAULT_EDGE_CHARS = 350
_REPLACEMENT_CHAR = "\uFFFD"


@dataclass(frozen=True)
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


@dataclass(frozen=True)
class CommandOutputSummary:
    """Bounded, sanitized metadata for a subprocess run."""

    run_id: str
    state: str
    exit_code: int | None
    stdout: OutputStreamSummary
    stderr: OutputStreamSummary
    retrieval_hint: str

    def as_metadata(self) -> dict[str, object]:
        return {
            "run_id": self.run_id,
            "state": self.state,
            "exit_code": self.exit_code,
            "stdout": self.stdout.as_metadata(),
            "stderr": self.stderr.as_metadata(),
            "retrieval_hint": self.retrieval_hint,
        }


def summarize_command_output(
    *,
    run_id: str,
    state: str,
    exit_code: int | None,
    stdout: str,
    stderr: str,
    max_preview_chars: int = _DEFAULT_MAX_PREVIEW_CHARS,
    edge_chars: int = _DEFAULT_EDGE_CHARS,
) -> CommandOutputSummary:
    """Return bounded, secret-sanitized stdout/stderr metadata."""

    return CommandOutputSummary(
        run_id=run_id,
        state=state,
        exit_code=exit_code,
        stdout=_summarize_stream(
            stream="stdout",
            text=stdout,
            max_preview_chars=max_preview_chars,
            edge_chars=edge_chars,
        ),
        stderr=_summarize_stream(
            stream="stderr",
            text=stderr,
            max_preview_chars=max_preview_chars,
            edge_chars=edge_chars,
        ),
        retrieval_hint="Use the explicit command log retrieval path for full stdout/stderr.",
    )


def _summarize_stream(
    *,
    stream: Literal["stdout", "stderr"],
    text: str,
    max_preview_chars: int,
    edge_chars: int,
) -> OutputStreamSummary:
    normalized = _normalize_text(text)
    sanitized = MemorySanitizer().sanitize(normalized)
    if max_preview_chars < 0:
        raise ValueError("max_preview_chars must be non-negative.")
    if edge_chars < 0:
        raise ValueError("edge_chars must be non-negative.")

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
