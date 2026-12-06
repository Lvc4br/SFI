"""Create shared cache for official economic indicator observations.

Revision ID: 0029_economic_indicator_cache
Revises: 0028_shopping_budgets
"""
from alembic import op
import sqlalchemy as sa

revision = "0029_economic_indicator_cache"
down_revision = "0028_shopping_budgets"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "economic_indicator_observations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("indicator_code", sa.String(length=40), nullable=False),
        sa.Column("observation_date", sa.Date(), nullable=False),
        sa.Column("value", sa.Numeric(20, 8), nullable=False),
        sa.Column(
            "source_name",
            sa.String(length=100),
            server_default="Banco Central do Brasil — SGS",
            nullable=False,
        ),
        sa.Column("source_series_code", sa.String(length=20), nullable=False),
        sa.Column("source_url", sa.String(length=500), nullable=False),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "indicator_code",
            "observation_date",
            name="uq_economic_indicator_observation_date",
        ),
    )
    op.create_index(
        "ix_economic_indicator_observations_code_date",
        "economic_indicator_observations",
        ["indicator_code", "observation_date"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_economic_indicator_observations_code_date",
        table_name="economic_indicator_observations",
    )
    op.drop_table("economic_indicator_observations")
