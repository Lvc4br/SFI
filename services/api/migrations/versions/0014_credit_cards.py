# ruff: noqa: E501
"""Add credit card purchase, installment and invoice core.

Revision ID: 0014_credit_cards
Revises: 0013_rate_limit_buckets
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0014_credit_cards"
down_revision = "0013_rate_limit_buckets"
branch_labels = None
depends_on = None


TENANT_TABLES = (
    "credit_cards",
    "credit_card_purchases",
    "credit_card_installments",
    "credit_card_invoices",
    "credit_card_invoice_payments",
)


def upgrade() -> None:
    op.create_table(
        "credit_cards",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("account_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("credit_limit", sa.Numeric(18, 2), nullable=False),
        sa.Column("closing_day", sa.SmallInteger(), nullable=False),
        sa.Column("due_day", sa.SmallInteger(), nullable=False),
        sa.Column("timezone", sa.String(64), nullable=False, server_default="America/Sao_Paulo"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("id", "user_id", name="uq_credit_cards_id_user"),
        sa.UniqueConstraint("user_id", "account_id", name="uq_credit_cards_user_account"),
        sa.ForeignKeyConstraint(["account_id", "user_id"], ["accounts.id", "accounts.user_id"], name="fk_credit_cards_account_owner", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.CheckConstraint("credit_limit > 0", name="ck_credit_cards_limit_positive"),
        sa.CheckConstraint("closing_day BETWEEN 1 AND 31", name="ck_credit_cards_closing_day"),
        sa.CheckConstraint("due_day BETWEEN 1 AND 31", name="ck_credit_cards_due_day"),
    )
    op.create_table(
        "credit_card_invoices",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("credit_card_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("period", sa.String(7), nullable=False),
        sa.Column("closing_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="open"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("id", "user_id", name="uq_credit_card_invoices_id_user"),
        sa.UniqueConstraint("user_id", "credit_card_id", "period", name="uq_credit_card_invoice_period"),
        sa.ForeignKeyConstraint(["credit_card_id", "user_id"], ["credit_cards.id", "credit_cards.user_id"], name="fk_credit_card_invoices_card_owner", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.CheckConstraint("status IN ('open','closed','partially_paid','paid')", name="ck_credit_card_invoice_status"),
    )
    op.create_table(
        "credit_card_purchases",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("credit_card_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("invoice_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("category_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("description", sa.String(160), nullable=False),
        sa.Column("total_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("installment_count", sa.SmallInteger(), nullable=False, server_default="1"),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("idempotency_key", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("id", "user_id", name="uq_credit_card_purchases_id_user"),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_credit_card_purchase_idempotency"),
        sa.ForeignKeyConstraint(["credit_card_id", "user_id"], ["credit_cards.id", "credit_cards.user_id"], name="fk_credit_card_purchases_card_owner", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["invoice_id", "user_id"], ["credit_card_invoices.id", "credit_card_invoices.user_id"], name="fk_credit_card_purchases_invoice_owner", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["category_id", "user_id"], ["categories.id", "categories.user_id"], name="fk_credit_card_purchases_category_owner", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.CheckConstraint("total_amount > 0", name="ck_credit_card_purchase_amount_positive"),
        sa.CheckConstraint("installment_count BETWEEN 1 AND 60", name="ck_credit_card_purchase_installments"),
    )
    op.create_table(
        "credit_card_installments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("purchase_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("invoice_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("installment_number", sa.SmallInteger(), nullable=False),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["purchase_id", "user_id"], ["credit_card_purchases.id", "credit_card_purchases.user_id"], name="fk_credit_card_installments_purchase_owner", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["invoice_id", "user_id"], ["credit_card_invoices.id", "credit_card_invoices.user_id"], name="fk_credit_card_installments_invoice_owner", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("user_id", "purchase_id", "installment_number", name="uq_credit_card_installment_number"),
        sa.CheckConstraint("installment_number BETWEEN 1 AND 60", name="ck_credit_card_installment_number"),
        sa.CheckConstraint("amount > 0", name="ck_credit_card_installment_amount_positive"),
    )
    op.create_table(
        "credit_card_invoice_payments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("invoice_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_account_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("transfer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("idempotency_key", sa.String(100), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reversed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reversal_idempotency_key", sa.String(100), nullable=True),
        sa.Column("reversal_transfer_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["invoice_id", "user_id"], ["credit_card_invoices.id", "credit_card_invoices.user_id"], name="fk_credit_card_payments_invoice_owner", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["source_account_id", "user_id"], ["accounts.id", "accounts.user_id"], name="fk_credit_card_payments_source_owner", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["transfer_id", "user_id"], ["transfers.id", "transfers.user_id"], name="fk_credit_card_payments_transfer_owner", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reversal_transfer_id", "user_id"], ["transfers.id", "transfers.user_id"], name="fk_credit_card_payment_reversal_transfer_owner", ondelete="RESTRICT"),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_credit_card_payment_idempotency"),
        sa.UniqueConstraint("user_id", "reversal_idempotency_key", name="uq_credit_card_payment_reversal_idempotency"),
        sa.CheckConstraint("amount > 0", name="ck_credit_card_payment_amount_positive"),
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
              credit_cards, credit_card_purchases, credit_card_installments,
              credit_card_invoices, credit_card_invoice_payments TO sfi_runtime;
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
