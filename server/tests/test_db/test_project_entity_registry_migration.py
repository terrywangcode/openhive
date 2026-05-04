"""Tests for project entity registry Alembic migration."""

from __future__ import annotations

import importlib
from unittest.mock import MagicMock, patch

migration = importlib.import_module("hive.db.migrations.versions.0048_project_entity_registry")

_TABLES = {"project_entities", "project_entity_aliases"}
_INDEXES = {
    "project_entities": {"idx_project_entities_project_type_status"},
    "project_entity_aliases": {"idx_project_entity_aliases_project_alias"},
}


def _build_inspector(*, tables: set[str], indexes: dict[str, set[str]]) -> MagicMock:
    inspector = MagicMock()
    inspector.has_table.side_effect = lambda table_name: table_name in tables
    inspector.get_indexes.side_effect = lambda table_name: [
        {"name": index_name} for index_name in sorted(indexes.get(table_name, set()))
    ]
    return inspector


def test_upgrade_creates_project_entity_tables_and_indexes() -> None:
    inspector = _build_inspector(tables=set(), indexes={table_name: set() for table_name in _TABLES})

    with (
        patch.object(migration.op, "get_bind", return_value=MagicMock()),
        patch.object(migration.sa, "inspect", return_value=inspector),
        patch.object(migration.op, "create_table") as mock_create_table,
        patch.object(migration.op, "create_index") as mock_create_index,
    ):
        migration.upgrade()

    assert [call.args[0] for call in mock_create_table.call_args_list] == [
        "project_entities",
        "project_entity_aliases",
    ]
    assert {
        (call.args[0], call.args[1], tuple(call.args[2]))
        for call in mock_create_index.call_args_list
    } == {
        (
            "idx_project_entities_project_type_status",
            "project_entities",
            ("project_id", "entity_type", "status"),
        ),
        ("idx_project_entity_aliases_project_alias", "project_entity_aliases", ("project_id", "alias")),
    }


def test_upgrade_skips_existing_project_entity_tables_and_indexes() -> None:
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
