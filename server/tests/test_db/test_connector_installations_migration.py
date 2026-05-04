"""Tests for connector installation and target binding Alembic migration."""

from __future__ import annotations

import importlib
from unittest.mock import MagicMock, patch

migration = importlib.import_module("hive.db.migrations.versions.0050_connector_installations")

_TABLES = {"connector_installations", "connector_target_bindings"}
_INDEXES = {
    "connector_installations": {"idx_connector_installations_project_status"},
    "connector_target_bindings": {
        "idx_connector_target_bindings_project_connector",
        "idx_connector_target_bindings_project_capability",
        "idx_connector_target_bindings_project_enabled",
    },
}


def _build_inspector(*, tables: set[str], indexes: dict[str, set[str]]) -> MagicMock:
    inspector = MagicMock()
    inspector.has_table.side_effect = lambda table_name: table_name in tables
    inspector.get_indexes.side_effect = lambda table_name: [
        {"name": index_name} for index_name in sorted(indexes.get(table_name, set()))
    ]
    return inspector


def test_upgrade_creates_connector_tables_and_indexes() -> None:
    inspector = _build_inspector(tables=set(), indexes={table_name: set() for table_name in _TABLES})

    with (
        patch.object(migration.op, "get_bind", return_value=MagicMock()),
        patch.object(migration.sa, "inspect", return_value=inspector),
        patch.object(migration.op, "create_table") as mock_create_table,
        patch.object(migration.op, "create_index") as mock_create_index,
    ):
        migration.upgrade()

    assert [call.args[0] for call in mock_create_table.call_args_list] == [
        "connector_installations",
        "connector_target_bindings",
    ]
    assert {
        (call.args[0], call.args[1], tuple(call.args[2]))
        for call in mock_create_index.call_args_list
    } == {
        (
            "idx_connector_installations_project_status",
            "connector_installations",
            ("project_id", "status"),
        ),
        (
            "idx_connector_target_bindings_project_connector",
            "connector_target_bindings",
            ("project_id", "connector_id"),
        ),
        (
            "idx_connector_target_bindings_project_capability",
            "connector_target_bindings",
            ("project_id", "capability_id"),
        ),
        (
            "idx_connector_target_bindings_project_enabled",
            "connector_target_bindings",
            ("project_id", "enabled"),
        ),
    }


def test_upgrade_skips_existing_connector_tables_and_indexes() -> None:
    inspector = _build_inspector(tables=set(_TABLES), indexes=_INDEXES)

    with (
        patch.object(migration.op, "get_bind", return_value=MagicMock()),
        patch.object(migration.sa, "inspect", return_value=inspector),
        patch.object(migration.op, "create_table") as mock_create_table,
        patch.object(migration.op, "create_index") as mock_create_index,
    ):
        migration.upgrade()

    mock_create_table.assert_not_called()
    mock_create_index.assert_not_called()
