"""Link price observations to confirmed fiscal document items.

Revision ID: 0025_fiscal_catalog_prices
Revises: 0024_catalog_price_history
"""
from alembic import op
import sqlalchemy as sa

revision = "0025_fiscal_catalog_prices"
down_revision = "0024_catalog_price_history"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "catalog_price_observations",
        sa.Column("source_type", sa.String(length=12), server_default="manual", nullable=False),
    )
    op.add_column(
        "catalog_price_observations",
        sa.Column("fiscal_document_item_id", sa.Uuid(), nullable=True),
    )
    op.add_column(
        "catalog_price_observations",
        sa.Column("source_quantity", sa.Numeric(28, 4), nullable=True),
    )
    op.add_column(
        "catalog_price_observations",
        sa.Column("source_unit", sa.String(length=8), nullable=True),
    )
    op.create_foreign_key(
        "fk_catalog_prices_fiscal_item_owner",
        "catalog_price_observations",
        "fiscal_document_items",
        ["fiscal_document_item_id", "user_id"],
        ["id", "user_id"],
        ondelete="CASCADE",
    )
    op.create_unique_constraint(
        "uq_catalog_prices_fiscal_item_user",
        "catalog_price_observations",
        ["user_id", "fiscal_document_item_id"],
    )
    op.create_check_constraint(
        "ck_catalog_prices_source_reference",
        "catalog_price_observations",
        "(source_type = 'manual' AND fiscal_document_item_id IS NULL "
        "AND source_quantity IS NULL AND source_unit IS NULL) OR "
        "(source_type = 'fiscal' AND fiscal_document_item_id IS NOT NULL "
        "AND source_quantity IS NOT NULL AND source_unit IS NOT NULL)",
    )
    op.create_check_constraint(
        "ck_catalog_prices_source_type",
        "catalog_price_observations",
        "source_type IN ('manual','fiscal')",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_catalog_prices_source_type",
        "catalog_price_observations",
        type_="check",
    )
    op.drop_constraint(
        "ck_catalog_prices_source_reference",
        "catalog_price_observations",
        type_="check",
    )
    op.drop_constraint(
        "uq_catalog_prices_fiscal_item_user",
        "catalog_price_observations",
        type_="unique",
    )
    op.drop_constraint(
        "fk_catalog_prices_fiscal_item_owner",
        "catalog_price_observations",
        type_="foreignkey",
    )
    op.drop_column("catalog_price_observations", "source_unit")
    op.drop_column("catalog_price_observations", "source_quantity")
    op.drop_column("catalog_price_observations", "fiscal_document_item_id")
    op.drop_column("catalog_price_observations", "source_type")
