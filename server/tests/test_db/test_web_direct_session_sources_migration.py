"""Tests for the web_direct conversation-session source migration."""

from __future__ import annotations

import importlib
from unittest.mock import MagicMock, patch

migration = importlib.import_module(
    "hive.db.migrations.versions.0029_web_direct_session_sources"
)


def _build_inspector(*, has_table: bool) -> MagicMock:
    inspector = MagicMock()
    inspector.has_table.return_value = has_table
    return inspector


def test_upgrade_skips_when_conversation_sessions_table_is_missing() -> None:
    inspector = _build_inspector(has_table=False)

    with (
        patch.object(migration.op, "get_bind", return_value=MagicMock()),
        patch.object(migration.sa, "inspect", return_value=inspector),
        patch.object(migration.op, "execute") as mock_execute,
    ):
        migration.upgrade()

    mock_execute.assert_not_called()


def test_upgrade_rewrites_legacy_web_sources_to_web_direct() -> None:
    inspector = _build_inspector(has_table=True)

    with (
        patch.object(migration.op, "get_bind", return_value=MagicMock()),
        patch.object(migration.sa, "inspect", return_value=inspector),
        patch.object(migration.op, "execute") as mock_execute,
    ):
        migration.upgrade()

    executed_sql = str(mock_execute.call_args.args[0])
    assert "UPDATE conversation_sessions" in executed_sql
    assert "SET source = 'web_direct'" in executed_sql
    assert "WHERE source = 'web'" in executed_sql


def test_downgrade_rewrites_web_direct_sources_back_to_web() -> None:
    inspector = _build_inspector(has_table=True)

    with (
        patch.object(migration.op, "get_bind", return_value=MagicMock()),
        patch.object(migration.sa, "inspect", return_value=inspector),
        patch.object(migration.op, "execute") as mock_execute,
    ):
        migration.downgrade()

    executed_sql = str(mock_execute.call_args.args[0])
    assert "UPDATE conversation_sessions" in executed_sql
    assert "SET source = 'web'" in executed_sql
    assert "WHERE source = 'web_direct'" in executed_sql
