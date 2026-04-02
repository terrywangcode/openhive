"""Tests for execution span tracing machinery in hive.tracing (#53)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from hive.tracing import (
    SpanRecord,
    drain_span_collector,
    flush_spans,
    init_span_collector,
    set_trace_id,
    span,
)


@pytest.mark.asyncio
async def test_span_creates_record():
    """A basic span should produce a SpanRecord with correct fields."""
    set_trace_id("abc123")
    init_span_collector()

    async with span("agent.run", project_id="proj1", agent_id="keeper:proj1", sender="alice"):
        pass

    collected = drain_span_collector()
    assert len(collected) == 1
    s = collected[0]
    assert isinstance(s, SpanRecord)
    assert s.run_id == ""
    assert s.operation == "agent.run"
    assert s.project_id == "proj1"
    assert s.agent_id == "keeper:proj1"
    assert s.trace_id == "abc123"
    assert s.parent_span_id is None  # root span
    assert s.status == "ok"
    assert s.duration_ms >= 0
    assert s.attributes["sender"] == "alice"


@pytest.mark.asyncio
async def test_span_nesting_parent_child():
    """Inner span should get outer span's span_id as parent."""
    init_span_collector()
    set_trace_id("trace_nest")

    async with span("outer", project_id="p", agent_id="a"):
        async with span("inner"):
            pass

    collected = drain_span_collector()
    assert len(collected) == 2
    inner = collected[0]  # inner finishes first
    outer = collected[1]
    assert inner.operation == "inner"
    assert outer.operation == "outer"
    assert inner.parent_span_id == outer.span_id
    assert outer.parent_span_id is None


@pytest.mark.asyncio
async def test_span_error_sets_status():
    """Exception inside span should set status='error' and re-raise."""
    init_span_collector()
    set_trace_id("trace_err")

    with pytest.raises(ValueError, match="boom"):
        async with span("failing.op", project_id="p", agent_id="a"):
            raise ValueError("boom")

    collected = drain_span_collector()
    assert len(collected) == 1
    assert collected[0].status == "error"
    assert collected[0].operation == "failing.op"


@pytest.mark.asyncio
async def test_collector_accumulates():
    """init, 3 spans, drain returns 3."""
    init_span_collector()
    set_trace_id("trace_acc")

    async with span("op1", project_id="p", agent_id="a"):
        pass
    async with span("op2", project_id="p", agent_id="a"):
        pass
    async with span("op3", project_id="p", agent_id="a"):
        pass

    collected = drain_span_collector()
    assert len(collected) == 3


@pytest.mark.asyncio
async def test_span_without_collector_noop():
    """When no collector is active, span should silently discard (no crash)."""
    # Drain any leftover collector from prior tests
    drain_span_collector()

    async with span("ghost.op", project_id="p", agent_id="a"):
        pass

    # Should not crash, collector is None so nothing accumulated
    collected = drain_span_collector()
    assert collected == []


@pytest.mark.asyncio
async def test_flush_spans_inserts():
    """flush_spans should add all records and commit."""
    records = [
        SpanRecord(
            id="r1", run_id="run_1", trace_id="t1", span_id="s1", parent_span_id=None,
            project_id="p1", agent_id="a1", operation="op1",
            status="ok", start_time=MagicMock(), duration_ms=42,
            attributes={"key": "val"},
        ),
    ]

    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    mock_session.commit = AsyncMock()

    mock_factory = MagicMock()
    mock_ctx = AsyncMock()
    mock_ctx.__aenter__ = AsyncMock(return_value=mock_session)
    mock_ctx.__aexit__ = AsyncMock(return_value=False)
    mock_factory.return_value = mock_ctx

    await flush_spans(records, mock_factory)

    mock_session.add.assert_called_once()
    mock_session.commit.assert_called_once()


@pytest.mark.asyncio
async def test_flush_spans_silent_failure():
    """commit raises → flush_spans logs warning but does not propagate exception."""
    records = [
        SpanRecord(
            id="r1", run_id="run_1", trace_id="t1", span_id="s1", parent_span_id=None,
            project_id="p1", agent_id="a1", operation="op1",
            status="ok", start_time=MagicMock(), duration_ms=42,
        ),
    ]

    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    mock_session.commit = AsyncMock(side_effect=RuntimeError("db down"))

    mock_factory = MagicMock()
    mock_ctx = AsyncMock()
    mock_ctx.__aenter__ = AsyncMock(return_value=mock_session)
    mock_ctx.__aexit__ = AsyncMock(return_value=False)
    mock_factory.return_value = mock_ctx

    # Should NOT raise
    await flush_spans(records, mock_factory)


@pytest.mark.asyncio
async def test_flush_spans_noop_when_empty():
    """flush_spans with empty list or None factory should be a no-op."""
    await flush_spans([], MagicMock())  # empty list
    await flush_spans([MagicMock()], None)  # None factory


@pytest.mark.asyncio
async def test_span_inherits_context():
    """Child span should inherit project_id/agent_id from parent context."""
    init_span_collector()
    set_trace_id("trace_inherit")

    async with span("root", project_id="proj_x", agent_id="keeper:x"):
        async with span("child"):  # no explicit project_id/agent_id
            pass

    collected = drain_span_collector()
    child = collected[0]
    assert child.project_id == "proj_x"
    assert child.agent_id == "keeper:x"
