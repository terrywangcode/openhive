"""Tests for trace-ID generation and context propagation."""

from __future__ import annotations

import structlog

from hive.tracing import clear_trace_id, generate_trace_id, get_trace_id, set_trace_id


def setup_function():
    """Ensure a clean structlog context before each test."""
    structlog.contextvars.clear_contextvars()


def teardown_function():
    clear_trace_id()


def test_generate_trace_id_is_16_hex_chars():
    tid = generate_trace_id()
    assert len(tid) == 16
    assert all(c in "0123456789abcdef" for c in tid)


def test_generate_trace_id_is_unique():
    assert generate_trace_id() != generate_trace_id()


def test_set_and_get_trace_id():
    set_trace_id("deadbeef01234567")
    assert get_trace_id() == "deadbeef01234567"


def test_get_trace_id_returns_empty_when_not_set():
    clear_trace_id()
    assert get_trace_id() == ""


def test_clear_trace_id_resets_to_empty():
    set_trace_id("abc")
    clear_trace_id()
    assert get_trace_id() == ""


def test_set_trace_id_binds_to_structlog_contextvars():
    set_trace_id("test_trace_42")
    ctx = structlog.contextvars.get_contextvars()
    assert ctx.get("trace_id") == "test_trace_42"


def test_clear_trace_id_removes_structlog_binding():
    set_trace_id("to_be_cleared")
    clear_trace_id()
    ctx = structlog.contextvars.get_contextvars()
    assert "trace_id" not in ctx or ctx.get("trace_id") == ""
