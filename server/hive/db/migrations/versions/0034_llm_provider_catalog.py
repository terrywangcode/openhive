"""Add admin-managed LLM provider catalog tables.

Revision ID: 0034_llm_provider_catalog
Revises: 0033_provider_neutral_inbox
Create Date: 2026-04-15
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0034_llm_provider_catalog"
down_revision = "0033_provider_neutral_inbox"
branch_labels = None
depends_on = None

_PROVIDER_TABLE = "llm_provider_catalog"
_MODEL_TABLE = "llm_provider_models"

_PROVIDER_SEED_ROWS = [
    {
        "provider_id": "anthropic",
        "adapter_type": "anthropic",
        "enabled": True,
        "display_name": "Anthropic",
        "base_url_override": None,
        "secret_binding_mode": "env",
        "secret_binding_status": "unknown",
        "secret_binding_error": None,
        "secret_last_checked_at": None,
        "updated_by": "migration:0034",
    },
    {
        "provider_id": "deepseek",
        "adapter_type": "openai_compatible",
        "enabled": True,
        "display_name": "DeepSeek",
        "base_url_override": None,
        "secret_binding_mode": "env",
        "secret_binding_status": "unknown",
        "secret_binding_error": None,
        "secret_last_checked_at": None,
        "updated_by": "migration:0034",
    },
    {
        "provider_id": "openai",
        "adapter_type": "openai_compatible",
        "enabled": True,
        "display_name": "OpenAI",
        "base_url_override": None,
        "secret_binding_mode": "env",
        "secret_binding_status": "unknown",
        "secret_binding_error": None,
        "secret_last_checked_at": None,
        "updated_by": "migration:0034",
    },
    {
        "provider_id": "ollama",
        "adapter_type": "openai_compatible",
        "enabled": True,
        "display_name": "Ollama",
        "base_url_override": None,
        "secret_binding_mode": "env",
        "secret_binding_status": "unknown",
        "secret_binding_error": None,
        "secret_last_checked_at": None,
        "updated_by": "migration:0034",
    },
    {
        "provider_id": "qwen",
        "adapter_type": "openai_compatible",
        "enabled": True,
        "display_name": "Qwen",
        "base_url_override": None,
        "secret_binding_mode": "env",
        "secret_binding_status": "unknown",
        "secret_binding_error": None,
        "secret_last_checked_at": None,
        "updated_by": "migration:0034",
    },
]

_MODEL_SEED_ROWS = [
    {
        "provider_id": "anthropic",
        "model_id": "claude-haiku-4-5-20251001",
        "enabled": True,
        "display_name": "claude-haiku-4-5-20251001",
        "updated_by": "migration:0034",
    },
    {
        "provider_id": "anthropic",
        "model_id": "claude-sonnet-4-6",
        "enabled": True,
        "display_name": "claude-sonnet-4-6",
        "updated_by": "migration:0034",
    },
    {
        "provider_id": "deepseek",
        "model_id": "deepseek-chat",
        "enabled": True,
        "display_name": "deepseek-chat",
        "updated_by": "migration:0034",
    },
    {
        "provider_id": "ollama",
        "model_id": "ollama/qwen2.5:14b",
        "enabled": True,
        "display_name": "ollama/qwen2.5:14b",
        "updated_by": "migration:0034",
    },
    {
        "provider_id": "qwen",
        "model_id": "MiniMax-M2.5",
        "enabled": True,
        "display_name": "MiniMax-M2.5",
        "updated_by": "migration:0034",
    },
    {
        "provider_id": "qwen",
        "model_id": "qwen-plus",
        "enabled": True,
        "display_name": "qwen-plus",
        "updated_by": "migration:0034",
    },
    {
        "provider_id": "qwen",
        "model_id": "qwen3-max",
        "enabled": True,
        "display_name": "qwen3-max",
        "updated_by": "migration:0034",
    },
    {
        "provider_id": "qwen",
        "model_id": "qwen3.5-plus",
        "enabled": True,
        "display_name": "qwen3.5-plus",
        "updated_by": "migration:0034",
    },
]


def _existing_index_names(inspector, table_name: str) -> set[str]:
    return {item["name"] for item in inspector.get_indexes(table_name)}


def _fetch_existing_ids(bind, *, table_name: str, column_name: str) -> set[str]:
    rows = bind.execute(sa.text(f"SELECT {column_name} FROM {table_name}")).fetchall()
    return {str(row[0]) for row in rows}


def _fetch_existing_model_pairs(bind) -> set[tuple[str, str]]:
    rows = bind.execute(sa.text(f"SELECT provider_id, model_id FROM {_MODEL_TABLE}")).fetchall()
    return {(str(row[0]), str(row[1])) for row in rows}


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table(_PROVIDER_TABLE):
        op.create_table(
            _PROVIDER_TABLE,
            sa.Column("provider_id", sa.String(length=64), primary_key=True),
            sa.Column("adapter_type", sa.String(length=64), nullable=False),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("display_name", sa.String(length=128), nullable=False),
            sa.Column("base_url_override", sa.Text(), nullable=True),
            sa.Column("secret_binding_mode", sa.String(length=32), nullable=False, server_default="env"),
            sa.Column("secret_binding_status", sa.String(length=32), nullable=False, server_default="unknown"),
            sa.Column("secret_binding_error", sa.Text(), nullable=True),
            sa.Column("secret_last_checked_at", sa.DateTime(), nullable=True),
            sa.Column("updated_by", sa.String(length=128), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True, server_default=sa.text("now()")),
            sa.Column("updated_at", sa.DateTime(), nullable=True, server_default=sa.text("now()")),
        )

    if not inspector.has_table(_MODEL_TABLE):
        op.create_table(
            _MODEL_TABLE,
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column(
                "provider_id",
                sa.String(length=64),
                sa.ForeignKey(f"{_PROVIDER_TABLE}.provider_id"),
                nullable=False,
            ),
            sa.Column("model_id", sa.String(length=128), nullable=False),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("display_name", sa.String(length=128), nullable=True),
            sa.Column("updated_by", sa.String(length=128), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True, server_default=sa.text("now()")),
            sa.Column("updated_at", sa.DateTime(), nullable=True, server_default=sa.text("now()")),
            sa.UniqueConstraint("provider_id", "model_id", name="uq_llm_provider_models_provider_model"),
        )

    inspector = sa.inspect(bind)
    if "idx_llm_provider_models_provider_enabled" not in _existing_index_names(inspector, _MODEL_TABLE):
        op.create_index(
            "idx_llm_provider_models_provider_enabled",
            _MODEL_TABLE,
            ["provider_id", "enabled", "updated_at"],
        )

    provider_table = sa.table(
        _PROVIDER_TABLE,
        sa.column("provider_id", sa.String(length=64)),
        sa.column("adapter_type", sa.String(length=64)),
        sa.column("enabled", sa.Boolean()),
        sa.column("display_name", sa.String(length=128)),
        sa.column("base_url_override", sa.Text()),
        sa.column("secret_binding_mode", sa.String(length=32)),
        sa.column("secret_binding_status", sa.String(length=32)),
        sa.column("secret_binding_error", sa.Text()),
        sa.column("secret_last_checked_at", sa.DateTime()),
        sa.column("updated_by", sa.String(length=128)),
    )
    existing_provider_ids = _fetch_existing_ids(bind, table_name=_PROVIDER_TABLE, column_name="provider_id")
    missing_provider_rows = [
        row for row in _PROVIDER_SEED_ROWS if row["provider_id"] not in existing_provider_ids
    ]
    if missing_provider_rows:
        op.bulk_insert(provider_table, missing_provider_rows)

    model_table = sa.table(
        _MODEL_TABLE,
        sa.column("provider_id", sa.String(length=64)),
        sa.column("model_id", sa.String(length=128)),
        sa.column("enabled", sa.Boolean()),
        sa.column("display_name", sa.String(length=128)),
        sa.column("updated_by", sa.String(length=128)),
    )
    existing_model_pairs = _fetch_existing_model_pairs(bind)
    missing_model_rows = [
        row for row in _MODEL_SEED_ROWS if (row["provider_id"], row["model_id"]) not in existing_model_pairs
    ]
    if missing_model_rows:
        op.bulk_insert(model_table, missing_model_rows)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if inspector.has_table(_MODEL_TABLE):
        if "idx_llm_provider_models_provider_enabled" in _existing_index_names(inspector, _MODEL_TABLE):
            op.drop_index("idx_llm_provider_models_provider_enabled", table_name=_MODEL_TABLE)
        op.drop_table(_MODEL_TABLE)

    if inspector.has_table(_PROVIDER_TABLE):
        op.drop_table(_PROVIDER_TABLE)
