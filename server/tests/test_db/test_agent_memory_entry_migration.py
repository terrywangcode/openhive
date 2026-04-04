"""Tests for the agent_memory_entries Alembic migration."""

from __future__ import annotations

import importlib
from unittest.mock import MagicMock, patch

migration_0024 = importlib.import_module("hive.db.migrations.versions.0024_agent_memory_entries")


def _build_inspector(*, tables: set[str], indexes: dict[str, set[str]]) -> MagicMock:
    inspector = MagicMock()
    inspector.has_table.side_effect = lambda table_name: table_name in tables
    inspector.get_indexes.side_effect = lambda table_name: [
        {"name": index_name} for index_name in sorted(indexes.get(table_name, set()))
    ]
    return inspector


def test_0024_upgrade_skips_existing_agent_memory_entries_table() -> None:
    inspector = _build_inspector(
        tables={"agent_memory_entries"},
        indexes={
            "agent_memory_entries": {
                "idx_agent_memory_entries_project_agent_created",
                "idx_agent_memory_entries_run_created",
                "idx_agent_memory_entries_session_created",
                "idx_agent_memory_entries_trace",
            }
        },
    )

    with (
        patch.object(migration_0024.op, "get_bind", return_value=MagicMock()),
        patch.object(migration_0024.sa, "inspect", return_value=inspector),
        patch.object(migration_0024.op, "create_table") as mock_create_table,
        patch.object(migration_0024.op, "create_index") as mock_create_index,
    ):
        migration_0024.upgrade()

    mock_create_table.assert_not_called()
    mock_create_index.assert_not_called()


def test_0024_upgrade_creates_table_and_missing_indexes() -> None:
    inspector = _build_inspector(
        tables=set(),
        indexes={"agent_memory_entries": set()},
    )

    with (
        patch.object(migration_0024.op, "get_bind", return_value=MagicMock()),
        patch.object(migration_0024.sa, "inspect", side_effect=[inspector, inspector]),
        patch.object(migration_0024.op, "create_table") as mock_create_table,
        patch.object(migration_0024.op, "create_index") as mock_create_index,
    ):
        migration_0024.upgrade()

    mock_create_table.assert_called_once()
    created_indexes = [
        (call.args[0], call.args[1], tuple(call.args[2]))
        for call in mock_create_index.call_args_list
    ]
    assert created_indexes == [
        (
            "idx_agent_memory_entries_project_agent_created",
            "agent_memory_entries",
            ("project_id", "agent_id", "created_at"),
        ),
        ("idx_agent_memory_entries_run_created", "agent_memory_entries", ("run_id", "created_at")),
        (
            "idx_agent_memory_entries_session_created",
            "agent_memory_entries",
            ("session_id", "created_at"),
        ),
        ("idx_agent_memory_entries_trace", "agent_memory_entries", ("trace_id",)),
    ]
