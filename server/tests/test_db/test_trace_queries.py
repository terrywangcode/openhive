"""Tests for trace query functions in hive.db.queries (#53)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from hive.db.queries import TraceListRow, get_trace_spans, list_traces


def _make_span_session(spans: list[MagicMock]) -> AsyncMock:
    """Return a mock AsyncSession whose execute() returns the given span objects."""
    scalars_mock = MagicMock()
    scalars_mock.all.return_value = spans

    result_mock = MagicMock()
    result_mock.scalars.return_value = scalars_mock

    session = AsyncMock()
    session.execute = AsyncMock(return_value=result_mock)
    return session


def _make_root_span(
    trace_id: str = "t1",
    agent_id: str = "keeper:p1",
    operation: str = "agent.run",
    status: str = "ok",
    duration_ms: int = 500,
    created_at: str = "2026-03-30",
    parent_span_id: str | None = None,
) -> MagicMock:
    s = MagicMock()
    s.trace_id = trace_id
    s.agent_id = agent_id
    s.operation = operation
    s.status = status
    s.duration_ms = duration_ms
    s.created_at = created_at
    s.parent_span_id = parent_span_id
    s.span_id = "s1"
    s.start_time = "2026-03-30T00:00:00"
    s.attributes = {"key": "val"}
    return s


@pytest.mark.asyncio
async def test_list_traces_root_spans_only():
    """list_traces should filter parent_span_id IS NULL in the compiled SQL."""
    session = _make_span_session([])
    await list_traces(session, project_id="proj1", days=7, limit=50)

    session.execute.assert_called_once()
    compiled = str(session.execute.call_args[0][0].compile(compile_kwargs={"literal_binds": True}))
    assert "parent_span_id IS NULL" in compiled


@pytest.mark.asyncio
async def test_list_traces_project_filter():
    """list_traces should scope to the given project_id."""
    session = _make_span_session([])
    await list_traces(session, project_id="my_proj", days=7)

    compiled = str(session.execute.call_args[0][0].compile(compile_kwargs={"literal_binds": True}))
    assert "my_proj" in compiled


@pytest.mark.asyncio
async def test_list_traces_returns_rows():
    root = _make_root_span()
    session = _make_span_session([root])
    result = await list_traces(session, project_id="p1")

    assert len(result) == 1
    assert isinstance(result[0], TraceListRow)
    assert result[0].trace_id == "t1"
    assert result[0].agent_id == "keeper:p1"
    assert result[0].duration_ms == 500


@pytest.mark.asyncio
async def test_get_trace_spans_returns_all():
    """get_trace_spans should filter by trace_id."""
    spans = [_make_root_span(trace_id="t42"), _make_root_span(trace_id="t42")]
    session = _make_span_session(spans)
    result = await get_trace_spans(session, project_id="p1", trace_id="t42")

    assert len(result) == 2
    compiled = str(session.execute.call_args[0][0].compile(compile_kwargs={"literal_binds": True}))
    assert "t42" in compiled


@pytest.mark.asyncio
async def test_get_trace_spans_project_scoped():
    """get_trace_spans should include project_id in the query."""
    session = _make_span_session([])
    await get_trace_spans(session, project_id="scoped_proj", trace_id="t1")

    compiled = str(session.execute.call_args[0][0].compile(compile_kwargs={"literal_binds": True}))
    assert "scoped_proj" in compiled
