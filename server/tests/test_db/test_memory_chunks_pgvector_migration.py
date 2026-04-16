"""Tests for the memory_chunks pgvector repair migration."""

from __future__ import annotations

import importlib
from unittest.mock import MagicMock, patch

migration = importlib.import_module("hive.db.migrations.versions.0036_memory_chunks_pgvector")


def _build_inspector(*, tables: set[str], indexes: dict[str, set[str]]) -> MagicMock:
    inspector = MagicMock()
    inspector.has_table.side_effect = lambda table_name: table_name in tables
    inspector.get_indexes.side_effect = lambda table_name: [
        {"name": index_name} for index_name in sorted(indexes.get(table_name, set()))
    ]
    return inspector


def _fetchone_result(row) -> MagicMock:
    result = MagicMock()
    result.fetchone.return_value = row
    return result


def test_upgrade_repairs_memory_chunks_schema_drift() -> None:
    bind = MagicMock()
    bind.execute.side_effect = [
        _fetchone_result(("jsonb",)),
        _fetchone_result(None),
    ]
    inspector = _build_inspector(
        tables={"memory_chunks"},
        indexes={"memory_chunks": {"idx_memory_chunks_project_agent", "uq_memory_chunks_agent_source_idx"}},
    )

    with (
        patch.object(migration.op, "get_bind", return_value=bind),
        patch.object(migration.sa, "inspect", return_value=inspector),
        patch.object(migration.op, "execute") as mock_execute,
    ):
        migration.upgrade()

    executed = [call.args[0] for call in mock_execute.call_args_list]
    assert executed[0] == "CREATE EXTENSION IF NOT EXISTS vector"
    assert any("ALTER COLUMN embedding TYPE public.vector(1536)" in statement for statement in executed)
    assert any("ADD COLUMN IF NOT EXISTS tsv tsvector" in statement for statement in executed)
    assert any("CREATE INDEX IF NOT EXISTS idx_memory_chunks_embedding" in statement for statement in executed)
    assert any("CREATE INDEX IF NOT EXISTS idx_memory_chunks_tsv" in statement for statement in executed)


def test_upgrade_skips_repairs_when_memory_chunks_already_matches_repo_schema() -> None:
    bind = MagicMock()
    bind.execute.side_effect = [
        _fetchone_result(("vector",)),
        _fetchone_result(("ALWAYS",)),
    ]
    inspector = _build_inspector(
        tables={"memory_chunks"},
        indexes={
            "memory_chunks": {
                "idx_memory_chunks_embedding",
                "idx_memory_chunks_project_agent",
                "idx_memory_chunks_tsv",
                "uq_memory_chunks_agent_source_idx",
            }
        },
    )

    with (
        patch.object(migration.op, "get_bind", return_value=bind),
        patch.object(migration.sa, "inspect", return_value=inspector),
        patch.object(migration.op, "execute") as mock_execute,
    ):
        migration.upgrade()

    mock_execute.assert_called_once_with("CREATE EXTENSION IF NOT EXISTS vector")
