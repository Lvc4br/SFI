"""Link pantry receipts to confirmed fiscal document items.

Revision ID: 0022_pantry_fiscal_items
Revises: 0021_pantry_input_units
"""
from alembic import op
import sqlalchemy as sa

revision = "0022_pantry_fiscal_items"
down_revision = "0021_pantry_input_units"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "pantry_operations",
        sa.Column("fiscal_document_item_id", sa.Uuid(), nullable=True),
    )
    op.create_unique_constraint(
        "uq_pantry_operations_fiscal_item_user",
        "pantry_operations",
        ["user_id", "fiscal_document_item_id"],
    )
    op.create_foreign_key(
        "fk_pantry_operations_fiscal_item_owner",
        "pantry_operations",
        "fiscal_document_items",
        ["fiscal_document_item_id", "user_id"],
        ["id", "user_id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_pantry_operations_fiscal_item_owner",
        "pantry_operations",
        type_="foreignkey",
    )
    op.drop_constraint(
        "uq_pantry_operations_fiscal_item_user",
        "pantry_operations",
        type_="unique",
    )
    op.drop_column("pantry_operations", "fiscal_document_item_id")
