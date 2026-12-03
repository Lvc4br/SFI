"""Allow audited disposal of expired pantry lots.

Revision ID: 0019_pantry_expiry_disposal
Revises: 0018_pantry_inventory
"""
from alembic import op
import sqlalchemy as sa

revision = "0019_pantry_expiry_disposal"
down_revision = "0018_pantry_inventory"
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
        existing_type=sa.String(length=3),
        type_=sa.String(length=8),
        existing_nullable=False,
    )
    op.create_check_constraint(
        "ck_pantry_operations_type",
        "pantry_operations",
        "operation_type IN ('in','out','discard')",
    )


def downgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (
            SELECT 1 FROM pantry_operations WHERE operation_type = 'discard'
          ) THEN
            RAISE EXCEPTION
              'Cannot downgrade pantry disposal while discard operations exist';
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
        existing_type=sa.String(length=8),
        type_=sa.String(length=3),
        existing_nullable=False,
    )
    op.create_check_constraint(
        "ck_pantry_operations_type",
        "pantry_operations",
        "operation_type IN ('in','out')",
    )
