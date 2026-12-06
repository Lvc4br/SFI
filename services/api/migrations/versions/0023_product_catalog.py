"""Create tenant-owned product catalog and variants.

Revision ID: 0023_product_catalog
Revises: 0022_pantry_fiscal_items
"""
from alembic import op
import sqlalchemy as sa

revision = "0023_product_catalog"
down_revision = "0022_pantry_fiscal_items"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "catalog_products",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("brand", sa.String(length=100), nullable=True),
        sa.Column("category", sa.String(length=80), nullable=True),
        sa.Column("barcode", sa.String(length=14), nullable=True),
        sa.Column("notes", sa.String(length=500), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("id", "user_id", name="uq_catalog_products_id_user"),
        sa.UniqueConstraint("user_id", "barcode", name="uq_catalog_products_user_barcode"),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_catalog_products_name_nonempty"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_catalog_products_user_active_name", "catalog_products", ["user_id", "is_active", "name"])
    op.create_table(
        "catalog_product_variants",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("variant_name", sa.String(length=120), nullable=False),
        sa.Column("barcode", sa.String(length=14), nullable=True),
        sa.Column("package_quantity", sa.Numeric(14, 3), nullable=False),
        sa.Column("package_unit", sa.String(length=2), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["product_id", "user_id"], ["catalog_products.id", "catalog_products.user_id"], name="fk_catalog_variants_product_owner", ondelete="RESTRICT"),
        sa.UniqueConstraint("id", "user_id", name="uq_catalog_variants_id_user"),
        sa.UniqueConstraint("user_id", "barcode", name="uq_catalog_variants_user_barcode"),
        sa.UniqueConstraint("product_id", "variant_name", name="uq_catalog_variants_product_name"),
        sa.CheckConstraint("package_quantity > 0", name="ck_catalog_variants_quantity_positive"),
        sa.CheckConstraint("package_unit IN ('un','kg','g','l','ml')", name="ck_catalog_variants_package_unit"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_catalog_variants_user_product", "catalog_product_variants", ["user_id", "product_id"])
    for table in ("catalog_products", "catalog_product_variants"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY sfi_user_isolation ON {table}
            USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
            WITH CHECK (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
        """)


def downgrade() -> None:
    for table in ("catalog_product_variants", "catalog_products"):
        op.execute(f"DROP POLICY IF EXISTS sfi_user_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_catalog_variants_user_product", table_name="catalog_product_variants")
    op.drop_table("catalog_product_variants")
    op.drop_index("ix_catalog_products_user_active_name", table_name="catalog_products")
    op.drop_table("catalog_products")
