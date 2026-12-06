"""Store the initial investment tracking baseline.

Revision ID: 0034_investment_tracking_baseline
Revises: 0033_investment_events
"""
from alembic import op
import sqlalchemy as sa

revision = "0034_investment_tracking_baseline"
down_revision = "0033_investment_events"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "investment_positions",
        sa.Column("tracking_start_date", sa.Date(), nullable=True),
    )
    op.add_column(
        "investment_positions",
        sa.Column("initial_quantity", sa.Numeric(24, 8), nullable=True),
    )
    op.add_column(
        "investment_positions",
        sa.Column("initial_average_cost_unit", sa.Numeric(20, 8), nullable=True),
    )
    op.execute("""
        UPDATE investment_positions
        SET tracking_start_date = created_at::date,
            initial_quantity = quantity,
            initial_average_cost_unit = average_cost_unit
    """)
    op.alter_column("investment_positions", "tracking_start_date", nullable=False)
    op.alter_column("investment_positions", "initial_quantity", nullable=False)
    op.alter_column("investment_positions", "initial_average_cost_unit", nullable=False)
    op.create_check_constraint(
        "ck_investment_positions_initial_quantity_positive",
        "investment_positions",
        "initial_quantity > 0",
    )
    op.create_check_constraint(
        "ck_investment_positions_initial_cost_nonnegative",
        "investment_positions",
        "initial_average_cost_unit >= 0",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_investment_positions_initial_cost_nonnegative",
        "investment_positions",
        type_="check",
    )
    op.drop_constraint(
        "ck_investment_positions_initial_quantity_positive",
        "investment_positions",
        type_="check",
    )
    op.drop_column("investment_positions", "initial_average_cost_unit")
    op.drop_column("investment_positions", "initial_quantity")
    op.drop_column("investment_positions", "tracking_start_date")
