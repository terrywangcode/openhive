"""Tests for the dev_tasks Alembic migration."""

from __future__ import annotations

import importlib
from unittest.mock import MagicMock, patch

migration = importlib.import_module("hive.db.migrations.versions.0017_dev_tasks")


def _build_inspector(*, tables: set[str], indexes: dict[str, set[str]]) -> MagicMock:
    inspector = MagicMock()
    inspector.has_table.side_effect = lambda table_name: table_name in tables
    inspector.get_indexes.side_effect = lambda table_name: [
        {"name": index_name} for index_name in sorted(indexes.get(table_name, set()))
    ]
    return inspector


def test_upgrade_skips_creating_existing_dev_task_tables_and_indexes() -> None:
    inspector = _build_inspector(
        tables={"dev_tasks", "dev_task_events"},
        indexes={
            "dev_tasks": {
                "idx_dev_tasks_project_created",
                "idx_dev_tasks_project_status",
                "idx_dev_tasks_agent_created",
            },
            "dev_task_events": {
                "idx_dev_task_events_task_created",
                "idx_dev_task_events_project_created",
            },
        },
    )

    with (
        patch.object(migration.op, "get_bind", return_value=MagicMock()),
        patch.object(migration.sa, "inspect", return_value=inspector),
        patch.object(migration.op, "create_table") as mock_create_table,
        patch.object(migration.op, "create_index") as mock_create_index,
    ):
        migration.upgrade()

    mock_create_table.assert_not_called()
    mock_create_index.assert_not_called()


def test_upgrade_backfills_missing_indexes_when_tables_already_exist() -> None:
    inspector = _build_inspector(
        tables={"dev_tasks", "dev_task_events"},
        indexes={
            "dev_tasks": {"idx_dev_tasks_project_created"},
            "dev_task_events": set(),
        },
    )

    with (
        patch.object(migration.op, "get_bind", return_value=MagicMock()),
        patch.object(migration.sa, "inspect", return_value=inspector),
        patch.object(migration.op, "create_index") as mock_create_index,
    ):
        migration.upgrade()

    created_indexes = [
        (call.args[0], call.args[1], tuple(call.args[2]))
        for call in mock_create_index.call_args_list
    ]
    assert created_indexes == [
        ("idx_dev_tasks_project_status", "dev_tasks", ("project_id", "status")),
        ("idx_dev_tasks_agent_created", "dev_tasks", ("requested_via_agent_id", "created_at")),
        ("idx_dev_task_events_task_created", "dev_task_events", ("task_id", "created_at")),
        ("idx_dev_task_events_project_created", "dev_task_events", ("project_id", "created_at")),
    ]
