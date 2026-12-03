"""Allow signed, audited pantry inventory adjustments.

Revision ID: 0020_pantry_adjustments
Revises: 0019_pantry_expiry_disposal
"""
from alembic import op
import sqlalchemy as sa

revision = "0020_pantry_adjustments"
down_revision = "0019_pantry_expiry_disposal"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint(
        "ck_pantry_operations_type",
        "pantry_operations",
        type_="check",
    )
    op.alter_column(
        "pantry_operations",
        "operation_type",
        existing_type=sa.String(length=8),
        type_=sa.String(length=12),
        existing_nullable=False,
    )
    op.create_check_constraint(
        "ck_pantry_operations_type",
        "pantry_operations",
        "operation_type IN ('in','out','discard','adjustment')",
    )


def downgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (
            SELECT 1 FROM pantry_operations WHERE operation_type = 'adjustment'
          ) THEN
            RAISE EXCEPTION
              'Cannot downgrade pantry adjustments while adjustment operations exist';
          END IF;
        END
        $$;
        """
    )
    op.drop_constraint(
        "ck_pantry_operations_type",
        "pantry_operations",
        type_="check",
    )
    op.alter_column(
        "pantry_operations",
        "operation_type",
        existing_type=sa.String(length=12),
        type_=sa.String(length=8),
        existing_nullable=False,
    )
    op.create_check_constraint(
        "ck_pantry_operations_type",
        "pantry_operations",
        "operation_type IN ('in','out','discard')",
    )
