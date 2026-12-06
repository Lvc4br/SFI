"""Add normalized catalog price history.

Revision ID: 0024_catalog_price_history
Revises: 0023_product_catalog
"""
from alembic import op
import sqlalchemy as sa

revision = "0024_catalog_price_history"
down_revision = "0023_product_catalog"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_catalog_variants_product_owner",
        "catalog_product_variants",
        ["id", "product_id", "user_id"],
    )
    op.create_table(
        "catalog_price_observations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("variant_id", sa.Uuid(), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("purchase_quantity", sa.Numeric(14, 3), nullable=False),
        sa.Column("total_price", sa.Numeric(18, 2), nullable=False),
        sa.Column("normalized_quantity", sa.Numeric(38, 6), nullable=False),
        sa.Column("normalized_unit", sa.String(length=2), nullable=False),
        sa.Column("normalized_unit_price", sa.Numeric(38, 12), nullable=False),
        sa.Column("note", sa.String(length=240), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["variant_id", "product_id", "user_id"],
            ["catalog_product_variants.id", "catalog_product_variants.product_id", "catalog_product_variants.user_id"],
            name="fk_catalog_prices_variant_owner",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("purchase_quantity > 0", name="ck_catalog_prices_purchase_quantity_positive"),
        sa.CheckConstraint("total_price > 0", name="ck_catalog_prices_total_positive"),
        sa.CheckConstraint("normalized_quantity > 0", name="ck_catalog_prices_normalized_quantity_positive"),
        sa.CheckConstraint("normalized_unit IN ('un','g','ml')", name="ck_catalog_prices_normalized_unit"),
        sa.CheckConstraint("normalized_unit_price > 0", name="ck_catalog_prices_unit_price_positive"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "user_id", name="uq_catalog_prices_id_user"),
    )
    op.create_index(
        "ix_catalog_prices_user_variant_observed",
        "catalog_price_observations",
        ["user_id", "variant_id", "observed_at"],
    )
    op.create_index(
        "ix_catalog_prices_user_product_observed",
        "catalog_price_observations",
        ["user_id", "product_id", "observed_at"],
    )
    op.execute("ALTER TABLE catalog_price_observations ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE catalog_price_observations FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY sfi_user_isolation ON catalog_price_observations
        USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
        WITH CHECK (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
    """)


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS sfi_user_isolation ON catalog_price_observations")
    op.execute("ALTER TABLE catalog_price_observations NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE catalog_price_observations DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_catalog_prices_user_product_observed", table_name="catalog_price_observations")
    op.drop_index("ix_catalog_prices_user_variant_observed", table_name="catalog_price_observations")
    op.drop_table("catalog_price_observations")
    op.drop_constraint(
        "uq_catalog_variants_product_owner",
        "catalog_product_variants",
        type_="unique",
    )
