"""Add model-level pricing to LLM provider catalog.

Revision ID: 0044_llm_provider_model_pricing
Revises: 0043_agent_run_states
Create Date: 2026-04-30
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0044_llm_provider_model_pricing"
down_revision = "0043_agent_run_states"
branch_labels = None
depends_on = None

_MODEL_TABLE = "llm_provider_models"

_PRICING_COLUMNS = {
    "input_price_usd_per_million": sa.Numeric(12, 6),
    "output_price_usd_per_million": sa.Numeric(12, 6),
    "cache_read_price_usd_per_million": sa.Numeric(12, 6),
    "cache_write_price_usd_per_million": sa.Numeric(12, 6),
    "pricing_source": sa.String(length=32),
    "pricing_updated_at": sa.DateTime(),
    "pricing_updated_by": sa.String(length=128),
}

_DEFAULT_MODEL_PRICING = [
    ("anthropic", "claude-sonnet-4-6", "3.00", "15.00"),
    ("anthropic", "claude-haiku-4-5-20251001", "1.00", "5.00"),
    ("qwen", "qwen3-max", "1.60", "6.40"),
]


def _column_names(inspector, table_name: str) -> set[str]:
    return {item["name"] for item in inspector.get_columns(table_name)}


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(_MODEL_TABLE):
        return

    existing_columns = _column_names(inspector, _MODEL_TABLE)
    for column_name, column_type in _PRICING_COLUMNS.items():
        if column_name == "pricing_source":
            column = sa.Column(column_name, column_type, nullable=False, server_default="unconfigured")
        else:
            column = sa.Column(column_name, column_type, nullable=True)
        if column_name not in existing_columns:
            op.add_column(_MODEL_TABLE, column)

    for provider_id, model_id, input_price, output_price in _DEFAULT_MODEL_PRICING:
        bind.execute(
            sa.text(
                f"""
                UPDATE {_MODEL_TABLE}
                SET input_price_usd_per_million = :input_price,
                    output_price_usd_per_million = :output_price,
                    cache_read_price_usd_per_million = NULL,
                    cache_write_price_usd_per_million = NULL,
                    pricing_source = 'default',
                    pricing_updated_at = now(),
                    pricing_updated_by = 'migration:0044'
                WHERE provider_id = :provider_id
                  AND model_id = :model_id
                  AND pricing_source = 'unconfigured'
                  AND input_price_usd_per_million IS NULL
                  AND output_price_usd_per_million IS NULL
                """
            ),
            {
                "provider_id": provider_id,
                "model_id": model_id,
                "input_price": input_price,
                "output_price": output_price,
            },
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(_MODEL_TABLE):
        return

    existing_columns = _column_names(inspector, _MODEL_TABLE)
    for column_name in reversed(_PRICING_COLUMNS):
        if column_name in existing_columns:
            op.drop_column(_MODEL_TABLE, column_name)
