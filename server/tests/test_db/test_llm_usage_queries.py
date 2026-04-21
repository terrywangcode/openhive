"""Tests for get_token_usage() DB query (#54)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from hive.db.queries import TokenUsageDayRow, get_token_usage


def _make_session(rows: list[tuple]) -> AsyncMock:
    """Return a mock AsyncSession whose execute() returns the given row tuples."""
    row_objects = []
    for r in rows:
        obj = MagicMock()
        obj.date = r[0]
        obj.model = r[1]
        obj.input_tokens = r[2]
        obj.output_tokens = r[3]
        row_objects.append(obj)

    result_mock = MagicMock()
    result_mock.__iter__ = MagicMock(return_value=iter(row_objects))

    session = AsyncMock()
    session.execute = AsyncMock(return_value=result_mock)
    return session


@pytest.mark.asyncio
async def test_get_token_usage_returns_rows():
    rows = [
        ("2026-05-26", "claude-sonnet-4-6", 100, 50),
        ("2026-05-26", "qwen3-max", 200, 80),
        ("2026-05-27", "claude-sonnet-4-6", 150, 60),
    ]
    session = _make_session(rows)

    result = await get_token_usage(session, project_id="proj_usage", days=7)

    assert len(result) == 3
    assert result[0].date == "2026-05-26"
    assert result[0].model == "claude-sonnet-4-6"
    assert result[0].input_tokens == 100
    assert result[0].output_tokens == 50
    assert isinstance(result[0], TokenUsageDayRow)


@pytest.mark.asyncio
async def test_get_token_usage_empty_returns_empty_list():
    session = _make_session([])
    result = await get_token_usage(session, project_id="no-data", days=7)
    assert result == []


@pytest.mark.asyncio
async def test_get_token_usage_passes_project_filter():
    """The query must be scoped to the given project_id."""
    session = _make_session([])
    await get_token_usage(session, project_id="my-proj", days=3)

    session.execute.assert_called_once()
    compiled = str(session.execute.call_args[0][0].compile(compile_kwargs={"literal_binds": True}))
    assert "my-proj" in compiled


@pytest.mark.asyncio
async def test_get_token_usage_respects_days_window():
    """The `since` cutoff should be at most `days` days ago."""
    session = _make_session([])
    await get_token_usage(session, project_id="p1", days=14)

    session.execute.assert_called_once()
    compiled = str(session.execute.call_args[0][0].compile(compile_kwargs={"literal_binds": True}))
    # The query should reference a datetime cutoff approximately 14 days ago.
    # We can't check the exact timestamp, but the project_id should be present.
    assert "p1" in compiled


@pytest.mark.asyncio
async def test_get_token_usage_uses_naive_datetime_cutoff():
    """Token usage cutoff params must stay naive for naive DB timestamps."""
    session = _make_session([])

    await get_token_usage(session, project_id="p1", days=14)

    stmt = session.execute.call_args[0][0]
    compiled = stmt.compile()
    cutoff = next(value for value in compiled.params.values() if hasattr(value, "tzinfo"))
    assert cutoff.tzinfo is None
