# ruff: noqa: E501
"""Add debts, savings goals and patrimony records.

Revision ID: 0015_debts_goals_patrimony
Revises: 0014_credit_cards
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0015_debts_goals_patrimony"
down_revision = "0014_credit_cards"
branch_labels = None
depends_on = None

TENANT_TABLES = (
    "debts",
    "debt_payments",
    "savings_goals",
    "goal_contributions",
    "patrimony_items",
)


def upgrade() -> None:
    op.create_table(
        "debts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("creditor", sa.String(100), nullable=True),
        sa.Column("debt_type", sa.String(24), nullable=False),
        sa.Column("original_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("current_balance", sa.Numeric(18, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="BRL"),
        sa.Column("interest_rate_apr", sa.Numeric(8, 4), nullable=True),
        sa.Column("due_day", sa.SmallInteger(), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("target_end_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(12), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("id", "user_id", name="uq_debts_id_user"),
        sa.CheckConstraint("original_amount > 0", name="ck_debts_original_positive"),
        sa.CheckConstraint("current_balance >= 0 AND current_balance <= original_amount", name="ck_debts_balance_range"),
        sa.CheckConstraint("interest_rate_apr IS NULL OR interest_rate_apr >= 0", name="ck_debts_interest_nonnegative"),
        sa.CheckConstraint("due_day IS NULL OR due_day BETWEEN 1 AND 31", name="ck_debts_due_day"),
        sa.CheckConstraint("status IN ('active','paid','archived')", name="ck_debts_status"),
    )
    op.create_table(
        "debt_payments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("debt_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("account_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("transaction_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("idempotency_key", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["debt_id", "user_id"], ["debts.id", "debts.user_id"], name="fk_debt_payments_debt_owner", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["account_id", "user_id"], ["accounts.id", "accounts.user_id"], name="fk_debt_payments_account_owner", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["transaction_id", "user_id"], ["transactions.id", "transactions.user_id"], name="fk_debt_payments_transaction_owner", ondelete="RESTRICT"),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_debt_payment_idempotency"),
        sa.UniqueConstraint("transaction_id", "user_id", name="uq_debt_payment_transaction"),
        sa.CheckConstraint("amount > 0", name="ck_debt_payments_amount_positive"),
    )
    op.create_table(
        "savings_goals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("target_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("current_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("currency", sa.String(3), nullable=False, server_default="BRL"),
        sa.Column("target_date", sa.Date(), nullable=True),
        sa.Column("target_account_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(12), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["target_account_id", "user_id"], ["accounts.id", "accounts.user_id"], name="fk_savings_goals_target_account_owner", ondelete="RESTRICT"),
        sa.UniqueConstraint("id", "user_id", name="uq_savings_goals_id_user"),
        sa.CheckConstraint("target_amount > 0", name="ck_savings_goals_target_positive"),
        sa.CheckConstraint("current_amount >= 0", name="ck_savings_goals_current_nonnegative"),
        sa.CheckConstraint("status IN ('active','completed','archived')", name="ck_savings_goals_status"),
    )
    op.create_table(
        "goal_contributions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("goal_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_account_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("destination_account_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("transfer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("idempotency_key", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["goal_id", "user_id"], ["savings_goals.id", "savings_goals.user_id"], name="fk_goal_contributions_goal_owner", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["source_account_id", "user_id"], ["accounts.id", "accounts.user_id"], name="fk_goal_contributions_source_owner", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["destination_account_id", "user_id"], ["accounts.id", "accounts.user_id"], name="fk_goal_contributions_destination_owner", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["transfer_id", "user_id"], ["transfers.id", "transfers.user_id"], name="fk_goal_contributions_transfer_owner", ondelete="RESTRICT"),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_goal_contribution_idempotency"),
        sa.UniqueConstraint("transfer_id", "user_id", name="uq_goal_contribution_transfer"),
        sa.CheckConstraint("amount > 0", name="ck_goal_contributions_amount_positive"),
    )
    op.create_table(
        "patrimony_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("item_type", sa.String(12), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("category", sa.String(40), nullable=False),
        sa.Column("current_value", sa.Numeric(18, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="BRL"),
        sa.Column("valuation_date", sa.Date(), nullable=False),
        sa.Column("notes", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.CheckConstraint("item_type IN ('asset','liability')", name="ck_patrimony_item_type"),
        sa.CheckConstraint("current_value >= 0", name="ck_patrimony_value_nonnegative"),
    )
    for table in TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY sfi_user_isolation ON {table}
            USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
            WITH CHECK (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
        """)
    op.execute("""
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sfi_runtime') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE ON
              debts, debt_payments, savings_goals, goal_contributions,
              patrimony_items TO sfi_runtime;
          END IF;
        END
        $$;
    """)


def downgrade() -> None:
    for table in reversed(TENANT_TABLES):
        op.execute(f"DROP POLICY IF EXISTS sfi_user_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
        op.drop_table(table)
