"""Tests for operational signal pack run Alembic migration."""

from __future__ import annotations

import importlib
from unittest.mock import MagicMock, patch

migration = importlib.import_module("hive.db.migrations.versions.0051_operational_signal_pack_runs")

_TABLE = "operational_signal_pack_runs"
_INDEXES = {
    "idx_operational_signal_pack_runs_project_pack_status",
    "idx_operational_signal_pack_runs_project_signal",
}


def _build_inspector(*, table_exists: bool, indexes: set[str]) -> MagicMock:
    inspector = MagicMock()
    inspector.has_table.side_effect = lambda table_name: table_exists if table_name == _TABLE else False
    inspector.get_indexes.side_effect = lambda table_name: [
        {"name": index_name} for index_name in sorted(indexes if table_name == _TABLE else set())
    ]
    return inspector


def test_upgrade_creates_operational_signal_pack_run_table_and_indexes() -> None:
    inspector = _build_inspector(table_exists=False, indexes=set())

    with (
        patch.object(migration.op, "get_bind", return_value=MagicMock()),
        patch.object(migration.sa, "inspect", return_value=inspector),
        patch.object(migration.op, "create_table") as mock_create_table,
        patch.object(migration.op, "create_index") as mock_create_index,
    ):
        migration.upgrade()

    assert mock_create_table.call_args.args[0] == _TABLE
    assert {
        (call.args[0], call.args[1], tuple(call.args[2]))
        for call in mock_create_index.call_args_list
    } == {
        (
            "idx_operational_signal_pack_runs_project_pack_status",
            _TABLE,
            ("project_id", "pack_id", "status", "created_at"),
        ),
        ("idx_operational_signal_pack_runs_project_signal", _TABLE, ("project_id", "signal_id")),
    }


def test_upgrade_skips_existing_operational_signal_pack_run_table_and_indexes() -> None:
    inspector = _build_inspector(table_exists=True, indexes=set(_INDEXES))

    with (
        patch.object(migration.op, "get_bind", return_value=MagicMock()),
        patch.object(migration.sa, "inspect", return_value=inspector),
        patch.object(migration.op, "create_table") as mock_create_table,
        patch.object(migration.op, "create_index") as mock_create_index,
    ):
        migration.upgrade()

    mock_create_table.assert_not_called()
    mock_create_index.assert_not_called()
