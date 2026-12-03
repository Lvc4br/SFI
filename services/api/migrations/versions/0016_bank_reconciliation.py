"""Add bank statement imports and reconciliation entries.

Revision ID: 0016_bank_reconciliation
Revises: 0015_debts_goals_patrimony
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0016_bank_reconciliation"
down_revision = "0015_debts_goals_patrimony"
branch_labels = None
depends_on = None

TENANT_TABLES = ("bank_statement_imports", "bank_statement_entries")


def upgrade() -> None:
    op.create_table(
        "bank_statement_imports",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("account_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("file_name", sa.String(180), nullable=False),
        sa.Column("file_sha256", sa.String(64), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["account_id", "user_id"], ["accounts.id", "accounts.user_id"],
            name="fk_bank_statement_imports_account_owner", ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("id", "user_id", name="uq_bank_statement_imports_id_user"),
        sa.UniqueConstraint("user_id", "account_id", "file_sha256", name="uq_bank_statement_imports_file"),
        sa.CheckConstraint("row_count > 0 AND row_count <= 5000", name="ck_bank_statement_imports_row_count"),
    )
    op.create_table(
        "bank_statement_entries",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("import_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("account_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("external_id", sa.String(120), nullable=True),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("description", sa.String(180), nullable=False),
        sa.Column("transaction_type", sa.String(10), nullable=False),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("status", sa.String(12), nullable=False, server_default="unmatched"),
        sa.Column("matched_transaction_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("matched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["import_id", "user_id"], ["bank_statement_imports.id", "bank_statement_imports.user_id"],
            name="fk_bank_statement_entries_import_owner", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["account_id", "user_id"], ["accounts.id", "accounts.user_id"],
            name="fk_bank_statement_entries_account_owner", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["matched_transaction_id", "user_id"], ["transactions.id", "transactions.user_id"],
            name="fk_bank_statement_entries_transaction_owner", ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("user_id", "account_id", "fingerprint", name="uq_bank_statement_entries_fingerprint"),
        sa.UniqueConstraint("matched_transaction_id", name="uq_bank_statement_entries_matched_transaction"),
        sa.CheckConstraint("amount > 0", name="ck_bank_statement_entries_amount_positive"),
        sa.CheckConstraint("transaction_type IN ('income','expense')", name="ck_bank_statement_entries_type"),
        sa.CheckConstraint("status IN ('unmatched','matched','ignored')", name="ck_bank_statement_entries_status"),
        sa.CheckConstraint(
            "(status = 'matched' AND matched_transaction_id IS NOT NULL) OR "
            "(status <> 'matched' AND matched_transaction_id IS NULL)",
            name="ck_bank_statement_entries_match_state",
        ),
    )
    op.create_index(
        "ix_bank_statement_imports_user_created",
        "bank_statement_imports", ["user_id", "created_at"],
    )
    op.create_index(
        "ix_bank_statement_entries_user_account_status_date",
        "bank_statement_entries", ["user_id", "account_id", "status", "occurred_at"],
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
              bank_statement_imports, bank_statement_entries TO sfi_runtime;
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
