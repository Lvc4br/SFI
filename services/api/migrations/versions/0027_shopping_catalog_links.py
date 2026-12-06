"""Link shopping list items to product catalog variants.

Revision ID: 0027_shopping_catalog_links
Revises: 0026_pantry_restock_preferences
"""
from alembic import op
import sqlalchemy as sa

revision = "0027_shopping_catalog_links"
down_revision = "0026_pantry_restock_preferences"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "shopping_list_items",
        sa.Column("catalog_product_id", sa.Uuid(), nullable=True),
    )
    op.add_column(
        "shopping_list_items",
        sa.Column("catalog_variant_id", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        "fk_shopping_items_catalog_product_owner",
        "shopping_list_items",
        "catalog_products",
        ["catalog_product_id", "user_id"],
        ["id", "user_id"],
        ondelete="RESTRICT",
    )
    op.create_unique_constraint(
        "uq_catalog_variants_product_owner",
        "catalog_product_variants",
        ["id", "product_id", "user_id"],
    )
    op.create_foreign_key(
        "fk_shopping_items_catalog_variant_owner",
        "shopping_list_items",
        "catalog_product_variants",
        ["catalog_variant_id", "catalog_product_id", "user_id"],
        ["id", "product_id", "user_id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "ck_shopping_items_catalog_mapping_pair",
        "shopping_list_items",
        "(catalog_product_id IS NULL AND catalog_variant_id IS NULL) OR "
        "(catalog_product_id IS NOT NULL AND catalog_variant_id IS NOT NULL)",
    )
    op.create_index(
        "ix_shopping_items_catalog_variant",
        "shopping_list_items",
        ["user_id", "catalog_variant_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_shopping_items_catalog_variant",
        table_name="shopping_list_items",
    )
    op.drop_constraint(
        "ck_shopping_items_catalog_mapping_pair",
        "shopping_list_items",
        type_="check",
    )
    op.drop_constraint(
        "fk_shopping_items_catalog_variant_owner",
        "shopping_list_items",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_shopping_items_catalog_product_owner",
        "shopping_list_items",
        type_="foreignkey",
    )
    op.drop_constraint(
        "uq_catalog_variants_product_owner",
        "catalog_product_variants",
        type_="unique",
    )
    op.drop_column("shopping_list_items", "catalog_variant_id")
    op.drop_column("shopping_list_items", "catalog_product_id")
