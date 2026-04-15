"""Helpers for bringing the database schema to the current Alembic head."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory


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


def run_pending_migrations(database_url: str, *, alembic_ini_path: Path | None = None) -> None:
    """Upgrade the configured database to Alembic head.

    The server creates missing tables on startup, but additive schema changes for
    existing tables must still flow through Alembic. Running ``upgrade head`` at
    startup prevents code/schema drift on long-lived local databases.
    """

    config = build_alembic_config(database_url, alembic_ini_path=alembic_ini_path)
    command.upgrade(config, "head")
