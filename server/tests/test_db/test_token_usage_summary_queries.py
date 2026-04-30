"""Tests for rollup-backed token usage summary queries."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from hive.db.queries import (
    TokenUsageScopeRow,
    bind_trace_llm_usage_to_session,
    get_account_token_usage,
    get_agent_token_usage_summary,
    get_project_token_usage_summary,
    get_session_token_usage_summary,
    record_llm_usage,
)


def _make_summary_session(rows: list[tuple]) -> AsyncMock:
    row_objects = []
    for scope_id, model, input_tokens, output_tokens, request_count in rows:
        obj = MagicMock()
        obj.scope_id = scope_id
        obj.model = model
        obj.input_tokens = input_tokens
        obj.output_tokens = output_tokens
        obj.cache_read_tokens = 0
        obj.cache_write_tokens = 0
        obj.request_count = request_count
        obj.error_count = 0
        obj.estimated_cost_usd = None
        row_objects.append(obj)

    result_mock = MagicMock()
    result_mock.__iter__ = MagicMock(return_value=iter(row_objects))

    session = AsyncMock()
    session.execute = AsyncMock(return_value=result_mock)
    return session


def _scalar_result(value: str | None) -> MagicMock:
    result = MagicMock()
    result.scalar_one_or_none.return_value = value
    return result


def _model_pricing_result(*, input_price="3.00", output_price="15.00") -> MagicMock:
    row = MagicMock()
    row.pricing_source = "default"
    row.input_price_usd_per_million = input_price
    row.output_price_usd_per_million = output_price
    row.cache_read_price_usd_per_million = None
    row.cache_write_price_usd_per_million = None
    result = MagicMock()
    result.scalars.return_value.first.return_value = row
    return result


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
    assert "token_usage_rollups" in compiled
    assert "scope_type" in compiled


@pytest.mark.asyncio
async def test_agent_summary_uses_naive_datetime_cutoff():
    session = _make_summary_session([])

    await get_agent_token_usage_summary(session, project_id="proj-test", days=14)

    stmt = session.execute.call_args[0][0]
    compiled = stmt.compile()
    cutoff = next(value for value in compiled.params.values() if hasattr(value, "tzinfo"))
    assert cutoff.tzinfo is None


@pytest.mark.asyncio
async def test_session_summary_uses_naive_datetime_cutoff():
    session = _make_summary_session([])

    await get_session_token_usage_summary(session, project_id="proj-test", days=14)

    stmt = session.execute.call_args[0][0]
    compiled = stmt.compile()
    cutoff = next(value for value in compiled.params.values() if hasattr(value, "tzinfo"))
    assert cutoff.tzinfo is None


@pytest.mark.asyncio
async def test_project_summary_uses_naive_datetime_cutoff():
    session = _make_summary_session([])

    await get_project_token_usage_summary(session, project_ids=["proj-test"], days=14)

    stmt = session.execute.call_args[0][0]
    compiled = stmt.compile()
    cutoff = next(value for value in compiled.params.values() if hasattr(value, "tzinfo"))
    assert cutoff.tzinfo is None


@pytest.mark.asyncio
async def test_account_usage_uses_naive_datetime_cutoff():
    session = AsyncMock()
    result_mock = MagicMock()
    result_mock.__iter__ = MagicMock(return_value=iter([]))
    session.execute = AsyncMock(return_value=result_mock)

    await get_account_token_usage(session, account_ids=["pm-test"], days=14)

    stmt = session.execute.call_args[0][0]
    compiled = stmt.compile()
    cutoff = next(value for value in compiled.params.values() if hasattr(value, "tzinfo"))
    assert cutoff.tzinfo is None


@pytest.mark.asyncio
async def test_account_usage_queries_account_rollups():
    session = _make_summary_session([])

    await get_account_token_usage(session, account_ids=["pm-test"], days=14)

    compiled = str(session.execute.call_args[0][0].compile(compile_kwargs={"literal_binds": True}))
    assert "scope_type = 'account'" in compiled
    assert "pm-test" in compiled


@pytest.mark.asyncio
async def test_record_llm_usage_adds_project_agent_session_and_account_rollups():
    session = AsyncMock()
    session.execute = AsyncMock(
        side_effect=[
            _scalar_result("pm_user"),
            _model_pricing_result(),
            MagicMock(),
            MagicMock(),
            MagicMock(),
            MagicMock(),
        ]
    )
    session.add = MagicMock()
    session.flush = AsyncMock()

    await record_llm_usage(
        session,
        id="usage_1",
        trace_id="trace_1",
        project_id="proj_1",
        agent_id="keeper:proj_1",
        session_id="sess_1",
        model="claude-sonnet-4-6",
        input_tokens=1200,
        output_tokens=300,
        cache_read_tokens=50,
        cache_write_tokens=20,
    )

    assert session.add.call_count == 1
    assert session.execute.await_count == 6


@pytest.mark.asyncio
async def test_bind_trace_llm_usage_to_session_updates_unbound_rows():
    usage = MagicMock()
    usage.id = "usage_1"
    usage.project_id = "proj_1"
    usage.agent_id = "keeper:proj_1"
    usage.model = "claude-sonnet-4-6"
    usage.input_tokens = 100
    usage.output_tokens = 25
    usage.cache_read_tokens = 0
    usage.cache_write_tokens = 0
    usage.created_at = None
    usage.session_id = None

    select_result = MagicMock()
    select_result.scalars.return_value.all.return_value = [usage]

    session = AsyncMock()
    session.execute = AsyncMock(side_effect=[select_result, _model_pricing_result(), MagicMock(), MagicMock()])
    session.commit = AsyncMock()

    bound_count = await bind_trace_llm_usage_to_session(
        session,
        project_id="proj_1",
        trace_id="trace_1",
        session_id="sess_1",
    )

    assert bound_count == 1
    assert usage.session_id == "sess_1"
    assert session.commit.await_count == 1
