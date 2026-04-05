"""Tests for the tool_artifacts Alembic migration."""

from __future__ import annotations

import importlib
from unittest.mock import MagicMock, patch

migration_0023 = importlib.import_module("hive.db.migrations.versions.0023_tool_artifacts")


def _build_inspector(*, tables: set[str], indexes: dict[str, set[str]]) -> MagicMock:
    inspector = MagicMock()
    inspector.has_table.side_effect = lambda table_name: table_name in tables
    inspector.get_indexes.side_effect = lambda table_name: [
        {"name": index_name} for index_name in sorted(indexes.get(table_name, set()))
    ]
    return inspector


def test_0023_upgrade_skips_existing_tool_artifact_table() -> None:
    inspector = _build_inspector(
        tables={"tool_artifacts"},
        indexes={
            "tool_artifacts": {
                "idx_tool_artifacts_run_created",
                "idx_tool_artifacts_project_created",
                "idx_tool_artifacts_context_tool_use",
            }
        },
    )

    with (
        patch.object(migration_0023.op, "get_bind", return_value=MagicMock()),
        patch.object(migration_0023.sa, "inspect", return_value=inspector),
        patch.object(migration_0023.op, "create_table") as mock_create_table,
        patch.object(migration_0023.op, "create_index") as mock_create_index,
    ):
        migration_0023.upgrade()

    mock_create_table.assert_not_called()
    mock_create_index.assert_not_called()


def test_0023_upgrade_creates_table_and_missing_indexes() -> None:
    inspector = _build_inspector(
        tables=set(),
        indexes={"tool_artifacts": set()},
    )

    with (
        patch.object(migration_0023.op, "get_bind", return_value=MagicMock()),
        patch.object(migration_0023.sa, "inspect", side_effect=[inspector, inspector]),
        patch.object(migration_0023.op, "create_table") as mock_create_table,
        patch.object(migration_0023.op, "create_index") as mock_create_index,
    ):
        migration_0023.upgrade()

    mock_create_table.assert_called_once()
    created_indexes = [
        (call.args[0], call.args[1], tuple(call.args[2]))
        for call in mock_create_index.call_args_list
    ]
    assert created_indexes == [
        ("idx_tool_artifacts_run_created", "tool_artifacts", ("run_id", "created_at")),
        ("idx_tool_artifacts_project_created", "tool_artifacts", ("project_id", "created_at")),
        (
            "idx_tool_artifacts_context_tool_use",
            "tool_artifacts",
            ("execution_context", "tool_use_id", "created_at"),
        ),
    ]
