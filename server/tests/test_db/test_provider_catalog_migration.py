"""Tests for the provider catalog Alembic migration."""

from __future__ import annotations

import importlib
from unittest.mock import MagicMock, patch

migration = importlib.import_module("hive.db.migrations.versions.0034_llm_provider_catalog")


def _build_inspector(*, tables: set[str], indexes: dict[str, set[str]]) -> MagicMock:
    inspector = MagicMock()
    inspector.has_table.side_effect = lambda table_name: table_name in tables
    inspector.get_indexes.side_effect = lambda table_name: [
        {"name": index_name} for index_name in sorted(indexes.get(table_name, set()))
    ]
    return inspector


def _result(rows: list[tuple[str, ...]]) -> MagicMock:
    result = MagicMock()
    result.fetchall.return_value = rows
    return result


def test_upgrade_creates_provider_catalog_tables_and_seeds_defaults_when_missing() -> None:
    inspector = _build_inspector(tables=set(), indexes={})
    bind = MagicMock()
    bind.execute.side_effect = [_result([]), _result([])]

    with (
        patch.object(migration.op, "get_bind", return_value=bind),
        patch.object(migration.sa, "inspect", return_value=inspector),
        patch.object(migration.op, "create_table") as mock_create_table,
        patch.object(migration.op, "create_index") as mock_create_index,
        patch.object(migration.op, "bulk_insert") as mock_bulk_insert,
    ):
        migration.upgrade()

    created_tables = [call.args[0] for call in mock_create_table.call_args_list]
    assert created_tables == ["llm_provider_catalog", "llm_provider_models"]
    mock_create_index.assert_called_once_with(
        "idx_llm_provider_models_provider_enabled",
        "llm_provider_models",
        ["provider_id", "enabled", "updated_at"],
    )
    assert mock_bulk_insert.call_count == 2
    provider_rows = mock_bulk_insert.call_args_list[0].args[1]
    model_rows = mock_bulk_insert.call_args_list[1].args[1]
    assert any(row["provider_id"] == "openai" for row in provider_rows)
    assert any(row["model_id"] == "qwen3-max" for row in model_rows)


def test_upgrade_backfills_missing_rows_without_recreating_existing_tables() -> None:
    inspector = _build_inspector(
        tables={"llm_provider_catalog", "llm_provider_models"},
        indexes={"llm_provider_models": {"idx_llm_provider_models_provider_enabled"}},
    )
    bind = MagicMock()
    bind.execute.side_effect = [
        _result([("anthropic",), ("deepseek",), ("openai",), ("ollama",), ("qwen",)]),
        _result(
            [
                ("anthropic", "claude-haiku-4-5-20251001"),
                ("anthropic", "claude-sonnet-4-6"),
                ("deepseek", "deepseek-chat"),
                ("ollama", "ollama/qwen2.5:14b"),
                ("qwen", "MiniMax-M2.5"),
                ("qwen", "qwen-plus"),
                ("qwen", "qwen3-max"),
                ("qwen", "qwen3.5-plus"),
            ]
        ),
    ]

    with (
        patch.object(migration.op, "get_bind", return_value=bind),
        patch.object(migration.sa, "inspect", return_value=inspector),
        patch.object(migration.op, "create_table") as mock_create_table,
        patch.object(migration.op, "create_index") as mock_create_index,
        patch.object(migration.op, "bulk_insert") as mock_bulk_insert,
    ):
        migration.upgrade()

    mock_create_table.assert_not_called()
    mock_create_index.assert_not_called()
    mock_bulk_insert.assert_not_called()
