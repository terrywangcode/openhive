"""Tests for execution-spine Alembic migrations."""

from __future__ import annotations

import importlib
from unittest.mock import MagicMock, patch

migration_0019 = importlib.import_module(
    "hive.db.migrations.versions.0019_agent_runs_execution_spine"
)
migration_0020 = importlib.import_module(
    "hive.db.migrations.versions.0020_token_usage_rollups"
)


def _build_inspector(
    *,
    tables: set[str],
    indexes: dict[str, set[str]],
    columns: dict[str, set[str]],
    unique_constraints: dict[str, set[str]] | None = None,
) -> MagicMock:
    inspector = MagicMock()
    inspector.has_table.side_effect = lambda table_name: table_name in tables
    inspector.get_indexes.side_effect = lambda table_name: [
        {"name": index_name} for index_name in sorted(indexes.get(table_name, set()))
    ]
    inspector.get_columns.side_effect = lambda table_name: [
        {"name": column_name} for column_name in sorted(columns.get(table_name, set()))
    ]
    inspector.get_unique_constraints.side_effect = lambda table_name: [
        {"name": constraint_name}
        for constraint_name in sorted((unique_constraints or {}).get(table_name, set()))
    ]
    return inspector


def test_0019_upgrade_skips_existing_execution_spine_tables() -> None:
    inspector = _build_inspector(
        tables={"llm_usage", "execution_spans", "agent_runs", "agent_run_events"},
        indexes={
            "agent_runs": {
                "idx_agent_runs_project_started",
                "idx_agent_runs_agent_started",
                "idx_agent_runs_trace",
            },
            "agent_run_events": {
                "idx_agent_run_events_run_sequence",
                "idx_agent_run_events_project_created",
            },
        },
        columns={
            "llm_usage": {"run_id"},
            "execution_spans": {"run_id"},
        },
    )

    with (
        patch.object(migration_0019.op, "get_bind", return_value=MagicMock()),
        patch.object(migration_0019.sa, "inspect", return_value=inspector),
        patch.object(migration_0019.op, "add_column") as mock_add_column,
        patch.object(migration_0019.op, "create_table") as mock_create_table,
        patch.object(migration_0019.op, "create_index") as mock_create_index,
    ):
        migration_0019.upgrade()

    mock_add_column.assert_not_called()
    mock_create_table.assert_not_called()
    mock_create_index.assert_not_called()


def test_0019_upgrade_backfills_missing_columns_and_indexes() -> None:
    inspector = _build_inspector(
        tables={"llm_usage", "execution_spans", "agent_runs", "agent_run_events"},
        indexes={
            "agent_runs": {"idx_agent_runs_project_started"},
            "agent_run_events": set(),
        },
        columns={
            "llm_usage": set(),
            "execution_spans": {"run_id"},
        },
    )

    with (
        patch.object(migration_0019.op, "get_bind", return_value=MagicMock()),
        patch.object(migration_0019.sa, "inspect", return_value=inspector),
        patch.object(migration_0019.op, "add_column") as mock_add_column,
        patch.object(migration_0019.op, "create_index") as mock_create_index,
    ):
        migration_0019.upgrade()

    added_columns = [(call.args[0], call.args[1].name) for call in mock_add_column.call_args_list]
    assert added_columns == [("llm_usage", "run_id")]

    created_indexes = [
        (call.args[0], call.args[1], tuple(call.args[2]))
        for call in mock_create_index.call_args_list
    ]
    assert created_indexes == [
        ("idx_agent_runs_agent_started", "agent_runs", ("agent_id", "started_at")),
        ("idx_agent_runs_trace", "agent_runs", ("trace_id",)),
        ("idx_agent_run_events_run_sequence", "agent_run_events", ("run_id", "sequence_no")),
        ("idx_agent_run_events_project_created", "agent_run_events", ("project_id", "created_at")),
    ]


def test_0020_upgrade_skips_existing_rollup_objects() -> None:
    inspector = _build_inspector(
        tables={"llm_usage", "token_usage_rollups"},
        indexes={
            "llm_usage": {"idx_llm_usage_session", "idx_llm_usage_trace"},
            "token_usage_rollups": {
                "idx_token_usage_rollups_project_bucket",
                "idx_token_usage_rollups_scope_bucket",
                "idx_token_usage_rollups_session_bucket",
            },
        },
        columns={
            "llm_usage": {"session_id", "cache_read_tokens", "cache_write_tokens"},
        },
        unique_constraints={
            "token_usage_rollups": {"uq_token_usage_rollups_bucket_scope_model"},
        },
    )

    with (
        patch.object(migration_0020.op, "get_bind", return_value=MagicMock()),
        patch.object(migration_0020.sa, "inspect", return_value=inspector),
        patch.object(migration_0020.op, "add_column") as mock_add_column,
        patch.object(migration_0020.op, "create_table") as mock_create_table,
        patch.object(migration_0020.op, "create_index") as mock_create_index,
        patch.object(
            migration_0020.op,
            "create_unique_constraint",
        ) as mock_create_unique_constraint,
    ):
        migration_0020.upgrade()

    mock_add_column.assert_not_called()
    mock_create_table.assert_not_called()
    mock_create_index.assert_not_called()
    mock_create_unique_constraint.assert_not_called()


def test_0020_upgrade_backfills_missing_columns_indexes_and_constraint() -> None:
    inspector = _build_inspector(
        tables={"llm_usage", "token_usage_rollups"},
        indexes={
            "llm_usage": set(),
            "token_usage_rollups": {"idx_token_usage_rollups_project_bucket"},
        },
        columns={
            "llm_usage": {"session_id"},
        },
        unique_constraints={
            "token_usage_rollups": set(),
        },
    )

    with (
        patch.object(migration_0020.op, "get_bind", return_value=MagicMock()),
        patch.object(migration_0020.sa, "inspect", return_value=inspector),
        patch.object(migration_0020.op, "add_column") as mock_add_column,
        patch.object(migration_0020.op, "create_index") as mock_create_index,
        patch.object(
            migration_0020.op,
            "create_unique_constraint",
        ) as mock_create_unique_constraint,
    ):
        migration_0020.upgrade()

    added_columns = [(call.args[0], call.args[1].name) for call in mock_add_column.call_args_list]
    assert added_columns == [
        ("llm_usage", "cache_read_tokens"),
        ("llm_usage", "cache_write_tokens"),
    ]

    mock_create_unique_constraint.assert_called_once_with(
        "uq_token_usage_rollups_bucket_scope_model",
        "token_usage_rollups",
        ["bucket_granularity", "bucket_start", "scope_type", "scope_id", "model"],
    )
    created_indexes = [
        (call.args[0], call.args[1], tuple(call.args[2]))
        for call in mock_create_index.call_args_list
    ]
    assert created_indexes == [
        ("idx_llm_usage_session", "llm_usage", ("session_id", "created_at")),
        ("idx_llm_usage_trace", "llm_usage", ("trace_id",)),
        ("idx_token_usage_rollups_scope_bucket", "token_usage_rollups", ("scope_type", "scope_id", "bucket_start")),
        ("idx_token_usage_rollups_session_bucket", "token_usage_rollups", ("session_id", "bucket_start")),
    ]
