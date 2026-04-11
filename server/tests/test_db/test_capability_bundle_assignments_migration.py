"""Tests for the capability_bundle_assignments Alembic migration."""

from __future__ import annotations

import importlib
from unittest.mock import MagicMock, patch

migration = importlib.import_module(
    "hive.db.migrations.versions.0028_capability_bundle_assignments"
)


def _build_inspector(*, tables: set[str], indexes: dict[str, set[str]]) -> MagicMock:
    inspector = MagicMock()
    inspector.has_table.side_effect = lambda table_name: table_name in tables
    inspector.get_indexes.side_effect = lambda table_name: [
        {"name": index_name} for index_name in sorted(indexes.get(table_name, set()))
    ]
    return inspector


def test_upgrade_creates_capability_bundle_assignments_table_and_indexes_when_missing() -> None:
    inspector = _build_inspector(tables=set(), indexes={})

    with (
        patch.object(migration.op, "get_bind", return_value=MagicMock()),
        patch.object(migration.sa, "inspect", return_value=inspector),
        patch.object(migration.op, "create_table") as mock_create_table,
        patch.object(migration.op, "create_index") as mock_create_index,
    ):
        migration.upgrade()

    mock_create_table.assert_called_once()
    created_indexes = [call.args[0] for call in mock_create_index.call_args_list]
    assert created_indexes == [
        "idx_capability_bundle_assignments_project_assigned",
        "idx_capability_bundle_assignments_agent_assigned",
    ]


def test_upgrade_backfills_missing_indexes_when_table_exists() -> None:
    inspector = _build_inspector(
        tables={"capability_bundle_assignments"},
        indexes={"capability_bundle_assignments": {"idx_capability_bundle_assignments_project_assigned"}},
    )

    with (
        patch.object(migration.op, "get_bind", return_value=MagicMock()),
        patch.object(migration.sa, "inspect", return_value=inspector),
        patch.object(migration.op, "create_table") as mock_create_table,
        patch.object(migration.op, "create_index") as mock_create_index,
    ):
        migration.upgrade()

    mock_create_table.assert_not_called()
    mock_create_index.assert_called_once_with(
        "idx_capability_bundle_assignments_agent_assigned",
        "capability_bundle_assignments",
        ["agent_id", "assigned_at"],
    )
