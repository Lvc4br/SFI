# ruff: noqa: E501
"""Add account statement reconciliation.

Revision ID: 0019_reconciliation
Revises: 0018_ai_consent
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0019_reconciliation"
down_revision = "0018_ai_consent"
branch_labels = None
depends_on = None

TENANT_TABLES = ("account_reconciliations", "reconciliation_items")


def upgrade() -> None:
    op.create_table(
        "account_reconciliations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("account_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("opening_balance", sa.Numeric(18, 2), nullable=False),
        sa.Column("closing_balance", sa.Numeric(18, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("source_hash", sa.String(64), nullable=True),
        sa.Column("status", sa.String(12), nullable=False, server_default="draft"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["account_id", "user_id"], ["accounts.id", "accounts.user_id"], name="fk_account_reconciliations_account_owner", ondelete="RESTRICT"),
        sa.UniqueConstraint("id", "user_id", name="uq_account_reconciliations_id_user"),
        sa.UniqueConstraint("user_id", "account_id", "source_hash", name="uq_account_reconciliation_source_hash"),
        sa.CheckConstraint("period_end >= period_start", name="ck_account_reconciliation_period"),
        sa.CheckConstraint("status IN ('draft','completed')", name="ck_account_reconciliation_status"),
    )
    op.create_table(
        "reconciliation_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("reconciliation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("transaction_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("suggested_transaction_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("external_reference", sa.String(120), nullable=True),
        sa.Column("description", sa.String(180), nullable=False),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("transaction_type", sa.String(8), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(12), nullable=False, server_default="unmatched"),
        sa.Column("matched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reconciliation_id", "user_id"], ["account_reconciliations.id", "account_reconciliations.user_id"], name="fk_reconciliation_items_header_owner", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["transaction_id", "user_id"], ["transactions.id", "transactions.user_id"], name="fk_reconciliation_items_transaction_owner", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["suggested_transaction_id", "user_id"], ["transactions.id", "transactions.user_id"], name="fk_reconciliation_items_suggested_transaction_owner", ondelete="RESTRICT"),
        sa.UniqueConstraint("id", "user_id", name="uq_reconciliation_items_id_user"),
        sa.UniqueConstraint("reconciliation_id", "external_reference", "user_id", name="uq_reconciliation_item_reference"),
        sa.UniqueConstraint("reconciliation_id", "transaction_id", "user_id", name="uq_reconciliation_item_transaction"),
        sa.CheckConstraint("amount > 0", name="ck_reconciliation_item_amount_positive"),
        sa.CheckConstraint("transaction_type IN ('income','expense')", name="ck_reconciliation_item_type"),
        sa.CheckConstraint("status IN ('matched','unmatched')", name="ck_reconciliation_item_status"),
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
              account_reconciliations, reconciliation_items TO sfi_runtime;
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
