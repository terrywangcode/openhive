"""Bounded subprocess and tool-output summaries."""

from __future__ import annotations

from dataclasses import dataclass, field

_REPLACEMENT_CHAR = "\ufffd"


@dataclass(frozen=True, slots=True)
class TextStreamSummary:
    """Bounded summary for one stdout/stderr-like text stream."""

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
class CommandOutputSummary:
    """Prompt-safe summary for a command run with optional artifact hints."""

    run_id: str
    state: str
    exit_code: int | None
    stdout: TextStreamSummary
    stderr: TextStreamSummary
    artifact_ids: tuple[str, ...] = ()
    retrieval_hint: str | None = None
    metadata: dict[str, str | int | bool] = field(default_factory=dict)

    def render(self) -> str:
        lines = [
            f"Command run {self.run_id} finished with state={self.state}, exit_code={self.exit_code}.",
            *self.stdout.render(),
        ]
        if self.stderr.total_chars:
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
    """Build a head/tail summary for one text stream."""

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
    max_inline_chars: int = 1200,
    max_inline_lines: int | None = None,
    artifact_ids: tuple[str, ...] = (),
    retrieval_hint: str | None = None,
) -> CommandOutputSummary:
    """Build a bounded summary for command stdout/stderr."""

    return CommandOutputSummary(
        run_id=run_id,
        state=state,
        exit_code=exit_code,
        stdout=summarize_text_stream(
            "stdout",
            stdout,
            max_inline_chars=max_inline_chars,
            max_inline_lines=max_inline_lines,
        ),
        stderr=summarize_text_stream(
            "stderr",
            stderr,
            max_inline_chars=max_inline_chars,
            max_inline_lines=max_inline_lines,
        ),
        artifact_ids=artifact_ids,
        retrieval_hint=retrieval_hint,
        metadata={
            "stdout_chars": len(sanitize_output_text(stdout)),
            "stderr_chars": len(sanitize_output_text(stderr)),
            "artifact_count": len(artifact_ids),
        },
    )
