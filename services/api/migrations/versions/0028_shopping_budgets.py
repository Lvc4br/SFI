"""Add shopping list budgets and item target prices.

Revision ID: 0028_shopping_budgets
Revises: 0027_shopping_catalog_links
"""
from alembic import op
import sqlalchemy as sa

revision = "0028_shopping_budgets"
down_revision = "0027_shopping_catalog_links"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "shopping_lists",
        sa.Column("budget_limit", sa.Numeric(18, 2), nullable=True),
    )
    op.add_column(
        "shopping_list_items",
        sa.Column("target_unit_price", sa.Numeric(18, 2), nullable=True),
    )
    op.create_check_constraint(
        "ck_shopping_lists_budget_nonnegative",
        "shopping_lists",
        "budget_limit IS NULL OR budget_limit >= 0",
    )
    op.create_check_constraint(
        "ck_shopping_items_target_price_nonnegative",
        "shopping_list_items",
        "target_unit_price IS NULL OR target_unit_price >= 0",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_shopping_items_target_price_nonnegative",
        "shopping_list_items",
        type_="check",
    )
    op.drop_constraint(
        "ck_shopping_lists_budget_nonnegative",
        "shopping_lists",
        type_="check",
    )
    op.drop_column("shopping_list_items", "target_unit_price")
    op.drop_column("shopping_lists", "budget_limit")
