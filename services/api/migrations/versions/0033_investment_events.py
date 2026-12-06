"""Add auditable investment events and allow closed positions.

Revision ID: 0033_investment_events
Revises: 0032_investment_portfolio
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0033_investment_events"
down_revision = "0032_investment_portfolio"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint(
        "ck_investment_positions_quantity_nonnegative",
        "investment_positions",
        type_="check",
    )
    op.create_check_constraint(
        "ck_investment_positions_quantity_nonnegative",
        "investment_positions",
        "quantity >= 0",
    )
    op.create_table(
        "investment_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("position_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(20), nullable=False),
        sa.Column("quantity", sa.Numeric(24, 8), nullable=True),
        sa.Column("unit_price", sa.Numeric(20, 8), nullable=True),
        sa.Column("gross_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("fees", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("taxes", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("net_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("realized_gain", sa.Numeric(18, 2), nullable=True),
        sa.Column("transaction_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.String(100), nullable=False),
        sa.Column("notes", sa.String(500), nullable=True),
        sa.Column("idempotency_key", sa.String(100), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["position_id", "user_id"],
            ["investment_positions.id", "investment_positions.user_id"],
            name="fk_investment_events_position_owner",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["transaction_id", "user_id"],
            ["transactions.id", "transactions.user_id"],
            name="fk_investment_events_transaction_owner",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("id", "user_id", name="uq_investment_events_id_user"),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_investment_events_idempotency"),
        sa.UniqueConstraint("transaction_id", "user_id", name="uq_investment_events_transaction"),
        sa.CheckConstraint(
            "event_type IN ('purchase','sale','dividend','interest')",
            name="ck_investment_events_type",
        ),
        sa.CheckConstraint("gross_amount >= 0", name="ck_investment_events_gross_nonnegative"),
        sa.CheckConstraint("fees >= 0 AND taxes >= 0", name="ck_investment_events_costs_nonnegative"),
        sa.CheckConstraint("net_amount >= 0", name="ck_investment_events_net_nonnegative"),
        sa.CheckConstraint(
            "((event_type IN ('purchase','sale') AND quantity > 0 AND unit_price >= 0) OR "
            "(event_type IN ('dividend','interest') AND quantity IS NULL AND unit_price IS NULL))",
            name="ck_investment_events_quantity_price",
        ),
        sa.CheckConstraint(
            "(event_type = 'purchase' AND net_amount = gross_amount + fees + taxes) OR "
            "(event_type IN ('sale','dividend','interest') AND net_amount = gross_amount - fees - taxes)",
            name="ck_investment_events_net_calculation",
        ),
        sa.CheckConstraint(
            "(event_type = 'sale' AND realized_gain IS NOT NULL) OR "
            "(event_type <> 'sale' AND realized_gain IS NULL)",
            name="ck_investment_events_realized_gain",
        ),
    )
    op.create_index(
        "ix_investment_events_user_position_occurred",
        "investment_events",
        ["user_id", "position_id", "occurred_at"],
    )
    op.execute("ALTER TABLE investment_events ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE investment_events FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY sfi_user_isolation ON investment_events
        USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
        WITH CHECK (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
    """)
    op.execute("""
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sfi_runtime') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE ON investment_events TO sfi_runtime;
          END IF;
        END
        $$;
    """)


def downgrade() -> None:
    op.execute("""
        DO $$
        BEGIN
          IF EXISTS (
            SELECT 1 FROM investment_positions WHERE quantity = 0
          ) THEN
            RAISE EXCEPTION
              'Cannot downgrade investment events while closed positions with zero quantity exist';
          END IF;
        END
        $$;
    """)
    op.execute("DROP POLICY IF EXISTS sfi_user_isolation ON investment_events")
    op.execute("ALTER TABLE investment_events NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE investment_events DISABLE ROW LEVEL SECURITY")
    op.drop_index(
        "ix_investment_events_user_position_occurred",
        table_name="investment_events",
    )
    op.drop_table("investment_events")
    op.drop_constraint(
        "ck_investment_positions_quantity_nonnegative",
        "investment_positions",
        type_="check",
    )
    op.create_check_constraint(
        "ck_investment_positions_quantity_positive",
        "investment_positions",
        "quantity > 0",
    )
