"""Distributed trace-ID support for the Hive platform.

A trace_id is generated at each request entry point (Feishu WS event or
HTTP API call) and propagated via Python contextvars.  All structlog output
within that request chain automatically includes the trace_id field.

Usage
-----
# At the entry point of each request:
    from hive.tracing import generate_trace_id, set_trace_id
    set_trace_id(generate_trace_id())

# In downstream handlers (no explicit passing needed):
    from hive.tracing import get_trace_id
    logger.info("something happened", trace_id=get_trace_id())
    # structlog also adds it automatically via bind_contextvars
"""
from __future__ import annotations

import contextvars
import uuid

import structlog

_TRACE_ID: contextvars.ContextVar[str] = contextvars.ContextVar("hive_trace_id", default="")


def generate_trace_id() -> str:
    """Return a compact 16-hex trace identifier (64-bit entropy)."""
    return uuid.uuid4().hex[:16]


def set_trace_id(trace_id: str) -> None:
    """Set *trace_id* in the current async context and bind it to structlog."""
    _TRACE_ID.set(trace_id)
    structlog.contextvars.bind_contextvars(trace_id=trace_id)


def get_trace_id() -> str:
    """Return the current trace_id (empty string if none is set)."""
    return _TRACE_ID.get()


def clear_trace_id() -> None:
    """Clear trace_id from the current context and structlog bindings."""
    _TRACE_ID.set("")
    structlog.contextvars.clear_contextvars()
