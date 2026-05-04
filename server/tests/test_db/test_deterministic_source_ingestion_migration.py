"""Tests for deterministic source ingestion Alembic migration."""

from __future__ import annotations

import importlib
from unittest.mock import MagicMock, patch

migration = importlib.import_module("hive.db.migrations.versions.0047_deterministic_source_ingestion")

_TABLES = {"source_bindings", "normalized_source_events"}
_INDEXES = {
    "source_bindings": {"idx_source_bindings_project_connector"},
    "normalized_source_events": {
        "idx_source_events_project_binding_created",
        "idx_source_events_project_source_created",
    },
}


def _build_inspector(*, tables: set[str], indexes: dict[str, set[str]]) -> MagicMock:
    inspector = MagicMock()
    inspector.has_table.side_effect = lambda table_name: table_name in tables
    inspector.get_indexes.side_effect = lambda table_name: [
        {"name": index_name} for index_name in sorted(indexes.get(table_name, set()))
    ]
    return inspector


def test_upgrade_creates_source_ingestion_tables_and_indexes() -> None:
    inspector = _build_inspector(tables=set(), indexes={table_name: set() for table_name in _TABLES})

    with (
        patch.object(migration.op, "get_bind", return_value=MagicMock()),
        patch.object(migration.sa, "inspect", return_value=inspector),
        patch.object(migration.op, "create_table") as mock_create_table,
        patch.object(migration.op, "create_index") as mock_create_index,
    ):
        migration.upgrade()

    assert [call.args[0] for call in mock_create_table.call_args_list] == [
        "source_bindings",
        "normalized_source_events",
    ]
    assert {
        (call.args[0], call.args[1], tuple(call.args[2]))
        for call in mock_create_index.call_args_list
    } == {
        ("idx_source_bindings_project_connector", "source_bindings", ("project_id", "connector_id")),
        (
            "idx_source_events_project_binding_created",
            "normalized_source_events",
            ("project_id", "source_binding_id", "created_at"),
        ),
        (
            "idx_source_events_project_source_created",
            "normalized_source_events",
            ("project_id", "source_type", "created_at"),
        ),
    }


def test_upgrade_skips_existing_source_ingestion_tables_and_indexes() -> None:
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
