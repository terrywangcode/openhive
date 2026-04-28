"""Tests for bounded command output summaries."""

from __future__ import annotations

from hive.runtime.command_output import decode_output_bytes, summarize_command_output, summarize_text_stream


def test_text_stream_summary_preserves_head_tail_and_counts_omissions() -> None:
    text = "\n".join(f"line {index}" for index in range(40))

    summary = summarize_text_stream("stdout", text, max_inline_chars=40, head_lines=3, tail_lines=2)

    assert summary.truncated is True
    assert summary.total_chars == len(text)
    assert summary.total_bytes == len(text.encode("utf-8"))
    assert summary.line_count == 40
    assert summary.head == ("line 0", "line 1", "line 2")
    assert summary.tail == ("line 38", "line 39")
    assert summary.omitted_chars > 0
    rendered = "\n".join(summary.render())
    assert "omitted" in rendered
    assert "line 0" in rendered
    assert "line 39" in rendered


def test_text_stream_summary_keeps_small_output_inline() -> None:
    summary = summarize_text_stream("stderr", "short\noutput", max_inline_chars=100)

    assert summary.truncated is False
    assert summary.omitted_chars == 0
    assert summary.head == ("short", "output")
    assert summary.tail == ()


def test_command_output_summary_includes_run_state_and_artifact_hints() -> None:
    summary = summarize_command_output(
        run_id="run_123",
        state="completed",
        exit_code=0,
        stdout="ok",
        stderr="warning",
        artifact_ids=("artifact_1",),
        retrieval_hint="Use get logs for full stdout/stderr.",
    )

    rendered = summary.render()
    assert "run_123" in rendered
    assert "state=completed" in rendered
    assert "exit_code=0" in rendered
    assert "artifact_1" in rendered
    assert "Use get logs" in rendered
    assert summary.metadata["stdout_chars"] == 2
    assert summary.metadata["stderr_chars"] == 7


def test_decode_output_bytes_replaces_invalid_utf8_and_nul() -> None:
    decoded = decode_output_bytes(b"ok\xff\x00done")

    assert "ok" in decoded
    assert "done" in decoded
    assert "\ufffd" in decoded
    assert "\x00" not in decoded
    assert "\\0" in decoded
