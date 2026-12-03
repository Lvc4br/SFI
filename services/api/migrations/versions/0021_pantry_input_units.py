"""Store original quantities and units for pantry operations.

Revision ID: 0021_pantry_input_units
Revises: 0020_pantry_adjustments
"""
from alembic import op
import sqlalchemy as sa

revision = "0021_pantry_input_units"
down_revision = "0020_pantry_adjustments"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "pantry_operations",
        sa.Column("input_quantity", sa.Numeric(14, 3), nullable=True),
    )
    op.add_column(
        "pantry_operations",
        sa.Column("input_unit", sa.String(2), nullable=True),
    )
    op.create_check_constraint(
        "ck_pantry_operations_input_quantity_positive",
        "pantry_operations",
        "input_quantity IS NULL OR input_quantity > 0",
    )
    op.create_check_constraint(
        "ck_pantry_operations_input_unit",
        "pantry_operations",
        "input_unit IS NULL OR input_unit IN ('un','kg','g','l','ml')",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_pantry_operations_input_unit",
        "pantry_operations",
        type_="check",
    )
    op.drop_constraint(
        "ck_pantry_operations_input_quantity_positive",
        "pantry_operations",
        type_="check",
    )
    op.drop_column("pantry_operations", "input_unit")
    op.drop_column("pantry_operations", "input_quantity")
