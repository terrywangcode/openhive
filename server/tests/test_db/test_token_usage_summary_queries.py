"""Tests for token usage summary queries by agent and session."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from hive.db.queries import (
    TokenUsageScopeRow,
    get_account_token_usage,
    get_agent_token_usage_summary,
    get_project_token_usage_summary,
    get_session_token_usage_summary,
)


def _make_summary_session(rows: list[tuple]) -> AsyncMock:
    row_objects = []
    for session_or_agent_id, model, input_tokens, output_tokens, request_count in rows:
        obj = MagicMock()
        obj.scope_id = session_or_agent_id
        obj.model = model
        obj.input_tokens = input_tokens
        obj.output_tokens = output_tokens
        obj.request_count = request_count
        row_objects.append(obj)

    result_mock = MagicMock()
    result_mock.__iter__ = MagicMock(return_value=iter(row_objects))

    session = AsyncMock()
    session.execute = AsyncMock(return_value=result_mock)
    return session


@pytest.mark.asyncio
async def test_get_agent_token_usage_summary_returns_rows():
    session = _make_summary_session([
        ("keeper:proj1", "claude-sonnet-4-6", 100, 50, 2),
        ("scout:proj1:grp1", "claude-haiku-4-5", 80, 40, 3),
    ])

    rows = await get_agent_token_usage_summary(session, project_id="proj1", days=7)

    assert len(rows) == 2
    assert isinstance(rows[0], TokenUsageScopeRow)
    assert rows[0].scope_id == "keeper:proj1"
    assert rows[0].request_count == 2


@pytest.mark.asyncio
async def test_get_session_token_usage_summary_returns_rows():
    session = _make_summary_session([
        ("sess_1", "claude-sonnet-4-6", 120, 60, 2),
    ])

    rows = await get_session_token_usage_summary(session, project_id="proj1", days=7)

    assert len(rows) == 1
    assert rows[0].scope_id == "sess_1"
    assert rows[0].model == "claude-sonnet-4-6"


@pytest.mark.asyncio
async def test_agent_summary_scopes_to_project():
    session = _make_summary_session([])

    await get_agent_token_usage_summary(session, project_id="proj-test", days=14)

    compiled = str(session.execute.call_args[0][0].compile(compile_kwargs={"literal_binds": True}))
    assert "proj-test" in compiled


@pytest.mark.asyncio
async def test_session_summary_uses_distinct_session_trace_subquery():
    session = _make_summary_session([])

    await get_session_token_usage_summary(session, project_id="proj-test", days=14)

    compiled = str(session.execute.call_args[0][0].compile(compile_kwargs={"literal_binds": True}))
    assert "conversation_messages" in compiled
    assert "trace_id" in compiled


@pytest.mark.asyncio
async def test_agent_summary_uses_naive_datetime_cutoff():
    session = _make_summary_session([])

    await get_agent_token_usage_summary(session, project_id="proj-test", days=14)

    stmt = session.execute.call_args[0][0]
    compiled = stmt.compile()
    assert compiled.params["created_at_1"].tzinfo is None


@pytest.mark.asyncio
async def test_session_summary_uses_naive_datetime_cutoff():
    session = _make_summary_session([])

    await get_session_token_usage_summary(session, project_id="proj-test", days=14)

    stmt = session.execute.call_args[0][0]
    compiled = stmt.compile()
    assert compiled.params["created_at_1"].tzinfo is None


@pytest.mark.asyncio
async def test_project_summary_uses_naive_datetime_cutoff():
    session = _make_summary_session([])

    await get_project_token_usage_summary(session, project_ids=["proj-test"], days=14)

    stmt = session.execute.call_args[0][0]
    compiled = stmt.compile()
    assert compiled.params["created_at_1"].tzinfo is None


@pytest.mark.asyncio
async def test_account_usage_uses_naive_datetime_cutoff():
    session = AsyncMock()
    result_mock = MagicMock()
    result_mock.__iter__ = MagicMock(return_value=iter([]))
    session.execute = AsyncMock(return_value=result_mock)

    await get_account_token_usage(session, project_ids=["proj-test"], days=14)

    stmt = session.execute.call_args[0][0]
    compiled = stmt.compile()
    assert compiled.params["created_at_1"].tzinfo is None
