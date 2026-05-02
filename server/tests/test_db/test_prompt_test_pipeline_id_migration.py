"""Tests for the prompt test pipeline_id repair migration."""

from __future__ import annotations

import importlib
from unittest.mock import MagicMock, patch

import sqlalchemy as sa

migration = importlib.import_module("hive.db.migrations.versions.0045_prompt_test_pipeline_id")


def _build_inspector(
    *,
    tables: set[str],
    columns: dict[str, set[str]],
    indexes: dict[str, set[str]] | None = None,
) -> MagicMock:
    inspector = MagicMock()
    inspector.has_table.side_effect = lambda table_name: table_name in tables
    inspector.get_columns.side_effect = lambda table_name: [
        {"name": column_name} for column_name in sorted(columns.get(table_name, set()))
    ]
    inspector.get_indexes.side_effect = lambda table_name: [
        {"name": index_name} for index_name in sorted((indexes or {}).get(table_name, set()))
    ]
    return inspector


def test_upgrade_renames_legacy_forager_id_to_pipeline_id() -> None:
    inspector = _build_inspector(
        tables={"prompt_test_results"},
        columns={"prompt_test_results": {"id", "project_id", "forager_id", "status"}},
        indexes={"prompt_test_results": {"idx_prompt_tests_project_status"}},
    )

    with (
        patch.object(migration.op, "get_bind", return_value=MagicMock()),
        patch.object(migration.sa, "inspect", return_value=inspector),
        patch.object(migration.op, "alter_column") as mock_alter_column,
        patch.object(migration.op, "add_column") as mock_add_column,
        patch.object(migration.op, "execute") as mock_execute,
    ):
        migration.upgrade()

    mock_alter_column.assert_called_once()
    assert mock_alter_column.call_args.args == ("prompt_test_results", "forager_id")
    assert mock_alter_column.call_args.kwargs["new_column_name"] == "pipeline_id"
    assert isinstance(mock_alter_column.call_args.kwargs["existing_type"], sa.String)
    assert mock_alter_column.call_args.kwargs["existing_type"].length == 128
    assert mock_alter_column.call_args.kwargs["existing_nullable"] is False
    mock_add_column.assert_not_called()
    mock_execute.assert_not_called()


def test_upgrade_adds_pipeline_id_when_no_legacy_column_exists() -> None:
    inspectors = [
        _build_inspector(
            tables={"prompt_test_results"},
            columns={"prompt_test_results": {"id", "project_id", "status"}},
            indexes={"prompt_test_results": set()},
        ),
        _build_inspector(
            tables={"prompt_test_results"},
            columns={"prompt_test_results": {"id", "project_id", "status", "pipeline_id"}},
            indexes={"prompt_test_results": set()},
        ),
    ]

    with (
        patch.object(migration.op, "get_bind", return_value=MagicMock()),
        patch.object(migration.sa, "inspect", side_effect=inspectors),
        patch.object(migration.op, "add_column") as mock_add_column,
        patch.object(migration.op, "alter_column") as mock_alter_column,
        patch.object(migration.op, "execute") as mock_execute,
        patch.object(migration.op, "create_index") as mock_create_index,
    ):
        migration.upgrade()

    mock_add_column.assert_called_once()
    assert mock_add_column.call_args.args[0] == "prompt_test_results"
    assert mock_add_column.call_args.args[1].name == "pipeline_id"
    mock_execute.assert_called_once()
    mock_alter_column.assert_called_once()
    assert mock_alter_column.call_args.args == ("prompt_test_results", "pipeline_id")
    assert isinstance(mock_alter_column.call_args.kwargs["existing_type"], sa.String)
    assert mock_alter_column.call_args.kwargs["existing_type"].length == 128
    assert mock_alter_column.call_args.kwargs["nullable"] is False
    mock_create_index.assert_called_once_with(
        "idx_prompt_tests_project_status",
        "prompt_test_results",
        ["project_id", "status"],
    )
