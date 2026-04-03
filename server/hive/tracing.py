"""Distributed trace-ID and execution span support for the Hive platform.

A trace_id is generated at each request entry point (Feishu WS event or
HTTP API call) and propagated via Python contextvars.  All structlog output
within that request chain automatically includes the trace_id field.

The span machinery adds hierarchical timing spans that are buffered during
agent execution and flushed to the database in one batch at the end.

Usage
-----
# At the entry point of each request:
    from hive.tracing import generate_trace_id, set_trace_id
    set_trace_id(generate_trace_id())

# In downstream handlers (no explicit passing needed):
    from hive.tracing import get_trace_id
    logger.info("something happened", trace_id=get_trace_id())
    # structlog also adds it automatically via bind_contextvars

# In agent runtime (span collection):
    from hive.tracing import init_span_collector, drain_span_collector, span, flush_spans
    init_span_collector()
    async with span("agent.run", project_id="proj1", agent_id="keeper:proj1"):
        ...
    collected = drain_span_collector()
    await flush_spans(collected, session_factory)
"""
from __future__ import annotations

import contextvars
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime

import structlog

_TRACE_ID: contextvars.ContextVar[str] = contextvars.ContextVar("hive_trace_id", default="")
_RUN_ID: contextvars.ContextVar[str] = contextvars.ContextVar("hive_run_id", default="")

logger = structlog.get_logger("hive.tracing")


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


def set_run_id(run_id: str) -> None:
    _RUN_ID.set(run_id)


def get_run_id() -> str:
    return _RUN_ID.get()


def clear_run_id() -> None:
    _RUN_ID.set("")


# ---------------------------------------------------------------------------
# Execution span machinery
# ---------------------------------------------------------------------------


@dataclass
class SpanRecord:
    """Internal domain object representing one execution span."""

    id: str
    run_id: str
    trace_id: str
    span_id: str
    parent_span_id: str | None
    project_id: str
    agent_id: str
    operation: str
    status: str
    start_time: datetime
    duration_ms: int
    attributes: dict = field(default_factory=dict)


# ContextVars for span hierarchy and buffered collection
_SPAN_ID: contextvars.ContextVar[str] = contextvars.ContextVar("hive_span_id", default="")
_SPAN_PROJECT_ID: contextvars.ContextVar[str] = contextvars.ContextVar("hive_span_project_id", default="")
_SPAN_AGENT_ID: contextvars.ContextVar[str] = contextvars.ContextVar("hive_span_agent_id", default="")
_SPAN_COLLECTOR: contextvars.ContextVar[list[SpanRecord] | None] = contextvars.ContextVar(
    "hive_span_collector", default=None
)


def init_span_collector() -> None:
    """Create a fresh span buffer for the current async context."""
    _SPAN_COLLECTOR.set([])


def has_span_collector() -> bool:
    """Return True when the current async context is collecting spans."""
    return _SPAN_COLLECTOR.get() is not None


def drain_span_collector() -> list[SpanRecord]:
    """Retrieve and clear the span buffer. Returns empty list if no collector."""
    collector = _SPAN_COLLECTOR.get()
    if collector is None:
        return []
    _SPAN_COLLECTOR.set(None)
    return collector


@asynccontextmanager
async def span(
    operation: str,
    project_id: str = "",
    agent_id: str = "",
    **attrs: object,
) -> AsyncGenerator[None]:
    """Async context manager that records a timed execution span.

    Reads parent_span_id from the current context. Inherits project_id/agent_id
    from context if not explicitly provided. On exception, sets status="error"
    and re-raises.

    If no span collector is active (init_span_collector() not called), the span
    is silently discarded — no crash.
    """
    parent_span_id = _SPAN_ID.get() or None
    new_span_id = uuid.uuid4().hex[:16]

    effective_project_id = project_id or _SPAN_PROJECT_ID.get()
    effective_agent_id = agent_id or _SPAN_AGENT_ID.get()

    # Push new span_id and inherited context
    token_span = _SPAN_ID.set(new_span_id)
    token_proj = _SPAN_PROJECT_ID.set(effective_project_id) if effective_project_id else None
    token_agent = _SPAN_AGENT_ID.set(effective_agent_id) if effective_agent_id else None

    start = datetime.now(UTC).replace(tzinfo=None)
    status = "ok"

    try:
        yield
    except Exception:
        status = "error"
        raise
    finally:
        elapsed_ms = int((datetime.now(UTC).replace(tzinfo=None) - start).total_seconds() * 1000)

        collector = _SPAN_COLLECTOR.get()
        if collector is not None:
            record = SpanRecord(
                id=uuid.uuid4().hex,
                run_id=get_run_id(),
                trace_id=get_trace_id(),
                span_id=new_span_id,
                parent_span_id=parent_span_id,
                project_id=effective_project_id,
                agent_id=effective_agent_id,
                operation=operation,
                status=status,
                start_time=start,
                duration_ms=elapsed_ms,
                attributes={k: v for k, v in attrs.items()},
            )
            collector.append(record)

        # Restore previous context
        _SPAN_ID.reset(token_span)
        if token_proj is not None:
            _SPAN_PROJECT_ID.reset(token_proj)
        if token_agent is not None:
            _SPAN_AGENT_ID.reset(token_agent)


async def flush_spans(spans: list[SpanRecord], session_factory: object | None) -> None:
    """Batch-insert span records to the database. Best-effort; never raises."""
    if not spans or session_factory is None:
        return

    try:
        from hive.db.models import ExecutionSpan

        async with session_factory() as session:  # type: ignore[operator]
            for s in spans:
                row = ExecutionSpan(
                    id=s.id,
                    run_id=s.run_id,
                    trace_id=s.trace_id,
                    span_id=s.span_id,
                    parent_span_id=s.parent_span_id,
                    project_id=s.project_id,
                    agent_id=s.agent_id,
                    operation=s.operation,
                    status=s.status,
                    start_time=s.start_time,
                    duration_ms=s.duration_ms,
                    attributes=s.attributes,
                )
                session.add(row)
            await session.commit()
    except Exception as exc:
        logger.warning("tracing.flush_spans_failed", count=len(spans), error=str(exc))
