"""Helpers for bringing the database schema to the current Alembic head."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.ext.asyncio import create_async_engine


@dataclass(frozen=True)
class _LegacyRevisionRepair:
    canonical_revision: str
    fallback_revision: str
    table_name: str
    required_columns: frozenset[str]
    required_indexes: frozenset[str]


_LEGACY_REVISION_REPAIRS: dict[str, _LegacyRevisionRepair] = {
    "0038_post_run_review_candidate_lifecycle": _LegacyRevisionRepair(
        canonical_revision="0038_post_run_review_lifecycle",
        fallback_revision="0037_post_run_review_candidates",
        table_name="post_run_review_candidates",
        required_columns=frozenset(
            {
                "review_count",
                "last_reviewed_at",
                "expires_at",
                "expired_at",
            }
        ),
        required_indexes=frozenset({"idx_post_run_review_candidates_status_expires"}),
    ),
    "0042_platform_extension_entitlement_rights": _LegacyRevisionRepair(
        canonical_revision="0042_extension_entitlements",
        fallback_revision="0041_extension_governance",
        table_name="platform_extension_entitlements",
        required_columns=frozenset(
            {
                "can_assign",
                "can_edit_local_copy",
                "can_pin_version",
                "can_upgrade_version",
                "can_override_source",
                "can_promote_shared",
            }
        ),
        required_indexes=frozenset(),
    ),
}


def build_alembic_config(
    database_url: str | None = None,
    *,
    alembic_ini_path: Path | None = None,
) -> Config:
    """Build the repo Alembic config used by both startup and K8s jobs."""

    server_dir = Path(__file__).resolve().parents[2]
    ini_path = alembic_ini_path or (server_dir / "alembic.ini")
    config = Config(str(ini_path))
    if database_url is not None:
        config.set_main_option("sqlalchemy.url", database_url)
    config.set_main_option(
        "script_location",
        str(server_dir / "hive" / "db" / "migrations"),
    )
    return config


def get_repo_migration_heads(*, alembic_ini_path: Path | None = None) -> set[str]:
    """Return the revision heads shipped in the current repository."""

    config = build_alembic_config(alembic_ini_path=alembic_ini_path)
    script_dir = ScriptDirectory.from_config(config)
    return set(script_dir.get_heads())


def _resolve_legacy_revision_target(sync_connection, revision: str) -> str:
    repair = _LEGACY_REVISION_REPAIRS.get(revision)
    if repair is None:
        return revision

    inspector = sa.inspect(sync_connection)
    if not inspector.has_table(repair.table_name):
        return repair.fallback_revision

    columns = {column["name"] for column in inspector.get_columns(repair.table_name)}
    indexes = {index["name"] for index in inspector.get_indexes(repair.table_name)}
    schema_matches_canonical_revision = repair.required_columns.issubset(columns) and repair.required_indexes.issubset(
        indexes
    )
    if schema_matches_canonical_revision:
        return repair.canonical_revision
    return repair.fallback_revision


async def _repair_legacy_revision_aliases(database_url: str) -> None:
    engine = create_async_engine(database_url)
    try:
        async with engine.begin() as connection:
            await connection.run_sync(repair_legacy_revision_aliases_for_sync_connection)
    finally:
        await engine.dispose()


def repair_legacy_revision_aliases_for_sync_connection(sync_connection: Connection) -> None:
    """Rewrite known stale Alembic revision ids before Alembic resolves heads."""

    try:
        result = sync_connection.execute(text("SELECT version_num FROM alembic_version"))
    except ProgrammingError as exc:
        if "alembic_version" not in str(exc).lower():
            raise
        return

    current_revisions = [str(row[0]) for row in result]
    for current_revision in current_revisions:
        if current_revision not in _LEGACY_REVISION_REPAIRS:
            continue
        target_revision = _resolve_legacy_revision_target(sync_connection, current_revision)
        if target_revision == current_revision:
            continue
        sync_connection.execute(
            text(
                "UPDATE alembic_version "
                "SET version_num = :target_revision "
                "WHERE version_num = :current_revision"
            ),
            {
                "target_revision": target_revision,
                "current_revision": current_revision,
            },
        )


def run_pending_migrations(database_url: str, *, alembic_ini_path: Path | None = None) -> None:
    """Upgrade the configured database to Alembic head.

    The server creates missing tables on startup, but additive schema changes for
    existing tables must still flow through Alembic. Running ``upgrade head`` at
    startup prevents code/schema drift on long-lived local databases.
    """

    asyncio.run(_repair_legacy_revision_aliases(database_url))
    config = build_alembic_config(database_url, alembic_ini_path=alembic_ini_path)
    command.upgrade(config, "head")
