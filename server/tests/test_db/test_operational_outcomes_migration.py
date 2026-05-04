"""Tests for operational action outcomes Alembic migration."""

from __future__ import annotations

import importlib
from unittest.mock import MagicMock, patch

migration = importlib.import_module("hive.db.migrations.versions.0049_operational_outcomes")

_INDEXES = {
    "operational_action_outcomes": {
        "idx_operational_action_outcomes_project_status_created",
        "idx_operational_action_outcomes_project_connector",
        "idx_operational_action_outcomes_project_execution",
        "idx_operational_action_outcomes_project_proposal",
    }
}


def _build_inspector(*, table_exists: bool, indexes: set[str]) -> MagicMock:
    inspector = MagicMock()
    inspector.has_table.side_effect = lambda table_name: table_exists and table_name == "operational_action_outcomes"
    inspector.get_indexes.side_effect = lambda table_name: [{"name": index_name} for index_name in sorted(indexes)]
    return inspector


def test_upgrade_creates_operational_outcome_table_and_indexes() -> None:
    inspector = _build_inspector(table_exists=False, indexes=set())

    with (
        patch.object(migration.op, "get_bind", return_value=MagicMock()),
        patch.object(migration.sa, "inspect", return_value=inspector),
        patch.object(migration.op, "create_table") as mock_create_table,
        patch.object(migration.op, "create_index") as mock_create_index,
    ):
        migration.upgrade()

    mock_create_table.assert_called_once()
    assert mock_create_table.call_args.args[0] == "operational_action_outcomes"
    assert {
        (call.args[0], call.args[1], tuple(call.args[2]))
        for call in mock_create_index.call_args_list
    } == {
        (
            "idx_operational_action_outcomes_project_status_created",
            "operational_action_outcomes",
            ("project_id", "status", "created_at"),
        ),
        (
            "idx_operational_action_outcomes_project_connector",
            "operational_action_outcomes",
            ("project_id", "connector_id"),
        ),
        (
            "idx_operational_action_outcomes_project_execution",
            "operational_action_outcomes",
            ("project_id", "execution_id"),
        ),
        (
            "idx_operational_action_outcomes_project_proposal",
            "operational_action_outcomes",
            ("project_id", "proposal_id"),
        ),
    }


def test_upgrade_skips_existing_operational_outcome_table_and_indexes() -> None:
    inspector = _build_inspector(table_exists=True, indexes=_INDEXES["operational_action_outcomes"])

    with (
        patch.object(migration.op, "get_bind", return_value=MagicMock()),
        patch.object(migration.sa, "inspect", return_value=inspector),
        patch.object(migration.op, "create_table") as mock_create_table,
        patch.object(migration.op, "create_index") as mock_create_index,
    ):
        migration.upgrade()

    mock_create_table.assert_not_called()
    mock_create_index.assert_not_called()
