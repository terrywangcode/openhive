"""Tests for the operational action records Alembic migration."""

from __future__ import annotations

import importlib
from unittest.mock import MagicMock, patch

migration = importlib.import_module("hive.db.migrations.versions.0046_operational_action_records")


_TABLES = {
    "operational_findings",
    "operational_action_proposals",
    "operational_action_executions",
    "operational_action_audit_events",
}

_INDEXES = {
    "operational_findings": {"idx_operational_findings_project_status_created"},
    "operational_action_proposals": {
        "idx_operational_action_proposals_project_status_created",
        "idx_operational_action_proposals_project_change",
    },
    "operational_action_executions": {
        "idx_operational_action_executions_project_status_created",
        "idx_operational_action_executions_project_proposal",
        "idx_operational_action_executions_project_change",
    },
    "operational_action_audit_events": {
        "idx_operational_action_audit_events_project_created",
        "idx_operational_action_audit_events_project_proposal",
        "idx_operational_action_audit_events_project_execution",
        "idx_operational_action_audit_events_project_change",
    },
}


def _build_inspector(*, tables: set[str], indexes: dict[str, set[str]]) -> MagicMock:
    inspector = MagicMock()
    inspector.has_table.side_effect = lambda table_name: table_name in tables
    inspector.get_indexes.side_effect = lambda table_name: [
        {"name": index_name} for index_name in sorted(indexes.get(table_name, set()))
    ]
    return inspector


def test_upgrade_creates_operational_action_tables_and_indexes() -> None:
    inspector = _build_inspector(
        tables=set(),
        indexes={table_name: set() for table_name in _TABLES},
    )

    with (
        patch.object(migration.op, "get_bind", return_value=MagicMock()),
        patch.object(migration.sa, "inspect", return_value=inspector),
        patch.object(migration.op, "create_table") as mock_create_table,
        patch.object(migration.op, "create_index") as mock_create_index,
    ):
        migration.upgrade()

    created_tables = [call.args[0] for call in mock_create_table.call_args_list]
    assert created_tables == [
        "operational_findings",
        "operational_action_proposals",
        "operational_action_executions",
        "operational_action_audit_events",
    ]
    created_indexes = {
        (call.args[0], call.args[1], tuple(call.args[2]))
        for call in mock_create_index.call_args_list
    }
    assert created_indexes == {
        (
            "idx_operational_findings_project_status_created",
            "operational_findings",
            ("project_id", "status", "created_at"),
        ),
        (
            "idx_operational_action_proposals_project_status_created",
            "operational_action_proposals",
            ("project_id", "status", "created_at"),
        ),
        (
            "idx_operational_action_proposals_project_change",
            "operational_action_proposals",
            ("project_id", "change_id"),
        ),
        (
            "idx_operational_action_executions_project_status_created",
            "operational_action_executions",
            ("project_id", "status", "created_at"),
        ),
        (
            "idx_operational_action_executions_project_proposal",
            "operational_action_executions",
            ("project_id", "proposal_id"),
        ),
        (
            "idx_operational_action_executions_project_change",
            "operational_action_executions",
            ("project_id", "change_id"),
        ),
        (
            "idx_operational_action_audit_events_project_created",
            "operational_action_audit_events",
            ("project_id", "created_at"),
        ),
        (
            "idx_operational_action_audit_events_project_proposal",
            "operational_action_audit_events",
            ("project_id", "proposal_id"),
        ),
        (
            "idx_operational_action_audit_events_project_execution",
            "operational_action_audit_events",
            ("project_id", "execution_id"),
        ),
        (
            "idx_operational_action_audit_events_project_change",
            "operational_action_audit_events",
            ("project_id", "change_id"),
        ),
    }


def test_upgrade_skips_existing_operational_action_tables_and_indexes() -> None:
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
