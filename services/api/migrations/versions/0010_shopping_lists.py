"""Add shopping lists and items with financial completion links.

Revision ID: 0010_shopping_lists
Revises: 0009_user_token_version
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0010_shopping_lists"
down_revision = "0009_user_token_version"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "shopping_lists",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_shopping_lists_user_id_users", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "user_id", name="uq_shopping_lists_id_user"),
    )
    op.create_index("ix_shopping_lists_user_created", "shopping_lists", ["user_id", "created_at"])
    op.create_table(
        "shopping_list_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("shopping_list_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("category_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("quantity", sa.Numeric(12, 3), nullable=False),
        sa.Column("estimated_unit_price", sa.Numeric(18, 2), nullable=True),
        sa.Column("actual_total", sa.Numeric(18, 2), nullable=True),
        sa.Column("is_completed", sa.Boolean(), nullable=False),
        sa.Column("expense_transaction_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_shopping_items_quantity_positive"),
        sa.CheckConstraint("estimated_unit_price IS NULL OR estimated_unit_price >= 0", name="ck_shopping_items_estimate_nonnegative"),
        sa.CheckConstraint("actual_total IS NULL OR actual_total >= 0", name="ck_shopping_items_actual_nonnegative"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_shopping_items_user_id_users", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["shopping_list_id", "user_id"], ["shopping_lists.id", "shopping_lists.user_id"], name="fk_shopping_items_list_owner", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["category_id", "user_id"], ["categories.id", "categories.user_id"], name="fk_shopping_items_category_owner", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["expense_transaction_id", "user_id"], ["transactions.id", "transactions.user_id"], name="fk_shopping_items_expense_owner", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "user_id", name="uq_shopping_items_id_user"),
        sa.UniqueConstraint("expense_transaction_id", name="uq_shopping_items_expense_transaction"),
    )
    op.create_index("ix_shopping_items_list_created", "shopping_list_items", ["shopping_list_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_shopping_items_list_created", table_name="shopping_list_items")
    op.drop_table("shopping_list_items")
    op.drop_index("ix_shopping_lists_user_created", table_name="shopping_lists")
    op.drop_table("shopping_lists")
