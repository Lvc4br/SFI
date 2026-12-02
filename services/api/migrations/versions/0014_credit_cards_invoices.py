"""Add credit cards, billing cycles, purchases, installments and invoice payments.

Revision ID: 0014_credit_cards_invoices
Revises: 0013_rate_limit_buckets
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0014_credit_cards_invoices"
down_revision = "0013_rate_limit_buckets"
branch_labels = None
depends_on = None


def _tenant_table(name, columns, constraints=(), indexes=()):
    op.create_table(
        name,
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        *columns,
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=f"fk_{name}_user", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "user_id", name=f"uq_{name}_id_user"),
        *constraints,
    )
    for index_name, fields in indexes:
        op.create_index(index_name, name, fields)


def upgrade() -> None:
    _tenant_table(
        "credit_cards",
        [
            sa.Column("account_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("name", sa.String(80), nullable=False),
            sa.Column("credit_limit", sa.Numeric(18, 2), nullable=False),
            sa.Column("closing_day", sa.Integer(), nullable=False),
            sa.Column("due_day", sa.Integer(), nullable=False),
            sa.Column("timezone", sa.String(64), nullable=False, server_default="America/Sao_Paulo"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        ],
        constraints=[
            sa.UniqueConstraint("user_id", "account_id", name="uq_credit_cards_user_account"),
            sa.ForeignKeyConstraint(["account_id", "user_id"], ["accounts.id", "accounts.user_id"], name="fk_credit_cards_account_owner", ondelete="RESTRICT"),
            sa.CheckConstraint("credit_limit > 0", name="ck_credit_cards_limit_positive"),
            sa.CheckConstraint("closing_day BETWEEN 1 AND 31", name="ck_credit_cards_closing_day"),
            sa.CheckConstraint("due_day BETWEEN 1 AND 31", name="ck_credit_cards_due_day"),
        ],
        indexes=[("ix_credit_cards_user", ["user_id"])],
    )
    _tenant_table(
        "credit_card_invoices",
        [
            sa.Column("credit_card_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
            sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
            sa.Column("due_date", sa.DateTime(timezone=True), nullable=False),
            sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        ],
        constraints=[
            sa.UniqueConstraint("user_id", "credit_card_id", "period_start", name="uq_credit_card_invoice_period"),
            sa.ForeignKeyConstraint(["credit_card_id", "user_id"], ["credit_cards.id", "credit_cards.user_id"], name="fk_credit_card_invoices_card_owner", ondelete="RESTRICT"),
            sa.CheckConstraint("period_end >= period_start", name="ck_credit_card_invoice_period"),
        ],
        indexes=[("ix_credit_card_invoices_user_due", ["user_id", "due_date"])],
    )
    _tenant_table(
        "credit_card_purchases",
        [
            sa.Column("credit_card_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("category_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("description", sa.String(160), nullable=False),
            sa.Column("amount", sa.Numeric(18, 2), nullable=False),
            sa.Column("installments_count", sa.Integer(), nullable=False),
            sa.Column("currency", sa.String(3), nullable=False),
            sa.Column("purchased_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("idempotency_key", sa.String(100), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        ],
        constraints=[
            sa.UniqueConstraint("user_id", "idempotency_key", name="uq_credit_card_purchases_idempotency"),
            sa.ForeignKeyConstraint(["credit_card_id", "user_id"], ["credit_cards.id", "credit_cards.user_id"], name="fk_credit_card_purchases_card_owner", ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["category_id", "user_id"], ["categories.id", "categories.user_id"], name="fk_credit_card_purchases_category_owner", ondelete="RESTRICT"),
            sa.CheckConstraint("amount > 0", name="ck_credit_card_purchases_amount_positive"),
            sa.CheckConstraint("installments_count BETWEEN 1 AND 48", name="ck_credit_card_purchases_installments"),
        ],
        indexes=[("ix_credit_card_purchases_user_date", ["user_id", "purchased_at"])],
    )
    _tenant_table(
        "credit_card_installments",
        [
            sa.Column("purchase_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("invoice_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("installment_number", sa.Integer(), nullable=False),
            sa.Column("amount", sa.Numeric(18, 2), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        ],
        constraints=[
            sa.UniqueConstraint("user_id", "purchase_id", "installment_number", name="uq_credit_card_installment_number"),
            sa.ForeignKeyConstraint(["purchase_id", "user_id"], ["credit_card_purchases.id", "credit_card_purchases.user_id"], name="fk_credit_card_installments_purchase_owner", ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["invoice_id", "user_id"], ["credit_card_invoices.id", "credit_card_invoices.user_id"], name="fk_credit_card_installments_invoice_owner", ondelete="RESTRICT"),
            sa.CheckConstraint("installment_number > 0", name="ck_credit_card_installment_number"),
            sa.CheckConstraint("amount > 0", name="ck_credit_card_installment_amount"),
        ],
        indexes=[("ix_credit_card_installments_invoice", ["user_id", "invoice_id"])],
    )
    _tenant_table(
        "credit_card_invoice_payments",
        [
            sa.Column("invoice_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("transfer_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("amount", sa.Numeric(18, 2), nullable=False),
            sa.Column("paid_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("reversed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        ],
        constraints=[
            sa.UniqueConstraint("transfer_id", name="uq_credit_card_invoice_payment_transfer"),
            sa.ForeignKeyConstraint(["invoice_id", "user_id"], ["credit_card_invoices.id", "credit_card_invoices.user_id"], name="fk_credit_card_invoice_payments_invoice_owner", ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["transfer_id", "user_id"], ["transfers.id", "transfers.user_id"], name="fk_credit_card_invoice_payments_transfer_owner", ondelete="RESTRICT"),
            sa.CheckConstraint("amount > 0", name="ck_credit_card_invoice_payment_amount"),
        ],
        indexes=[("ix_credit_card_invoice_payments_invoice", ["user_id", "invoice_id"])],
    )

    for table in ("credit_cards", "credit_card_invoices", "credit_card_purchases", "credit_card_installments", "credit_card_invoice_payments"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY sfi_user_isolation ON {table}
            USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
            WITH CHECK (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
        """)


def downgrade() -> None:
    for table in ("credit_card_invoice_payments", "credit_card_installments", "credit_card_purchases", "credit_card_invoices", "credit_cards"):
        op.execute(f"DROP POLICY IF EXISTS sfi_user_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
        op.drop_table(table)
