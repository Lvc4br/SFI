"""Add immutable card-purchase reversals and installment allocations.

Revision ID: 0041_card_purchase_reversals
Revises: 0040_private_obj_expiry
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0041_card_purchase_reversals"
down_revision = "0040_private_obj_expiry"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_credit_card_installments_id_user_invoice",
        "credit_card_installments",
        ["id", "user_id", "invoice_id"],
    )
    op.create_table(
        "credit_card_purchase_reversals",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("purchase_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("idempotency_key", sa.String(100), nullable=False),
        sa.Column("reason", sa.String(500), nullable=True),
        sa.Column("reversed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_cc_purchase_reversals_user", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["purchase_id", "user_id"],
            ["credit_card_purchases.id", "credit_card_purchases.user_id"],
            name="fk_cc_purchase_reversals_purchase_owner", ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "user_id", name="uq_cc_purchase_reversals_id_user"),
        sa.UniqueConstraint("user_id", "purchase_id", name="uq_cc_purchase_reversal_purchase"),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_cc_purchase_reversal_idempotency"),
        sa.CheckConstraint("amount > 0", name="ck_cc_purchase_reversal_amount"),
    )
    op.create_table(
        "credit_card_purchase_reversal_allocations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("reversal_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("installment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("invoice_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_cc_purchase_reversal_alloc_user", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["reversal_id", "user_id"],
            ["credit_card_purchase_reversals.id", "credit_card_purchase_reversals.user_id"],
            name="fk_cc_purchase_reversal_alloc_reversal_owner", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["installment_id", "user_id", "invoice_id"],
            [
                "credit_card_installments.id",
                "credit_card_installments.user_id",
                "credit_card_installments.invoice_id",
            ],
            name="fk_cc_purchase_reversal_alloc_installment_owner", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["invoice_id", "user_id"],
            ["credit_card_invoices.id", "credit_card_invoices.user_id"],
            name="fk_cc_purchase_reversal_alloc_invoice_owner", ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "user_id", name="uq_cc_purchase_reversal_alloc_id_user"),
        sa.UniqueConstraint("user_id", "reversal_id", "installment_id", name="uq_cc_purchase_reversal_alloc_installment"),
        sa.CheckConstraint("amount > 0", name="ck_cc_purchase_reversal_alloc_amount"),
    )
    op.create_index(
        "ix_cc_purchase_reversal_alloc_invoice",
        "credit_card_purchase_reversal_allocations",
        ["user_id", "invoice_id"],
    )
    op.execute("""
        CREATE FUNCTION sfi_reject_card_purchase_reversal_mutation()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $function$
        BEGIN
            RAISE EXCEPTION 'Card purchase reversal history is immutable'
                USING ERRCODE = '55000';
        END;
        $function$
    """)
    op.execute("""
        CREATE TRIGGER trg_cc_purchase_reversals_immutable
        BEFORE UPDATE OR DELETE ON credit_card_purchase_reversals
        FOR EACH ROW EXECUTE FUNCTION sfi_reject_card_purchase_reversal_mutation()
    """)
    op.execute("""
        CREATE TRIGGER trg_cc_purchase_reversal_allocations_immutable
        BEFORE UPDATE OR DELETE ON credit_card_purchase_reversal_allocations
        FOR EACH ROW EXECUTE FUNCTION sfi_reject_card_purchase_reversal_mutation()
    """)
    for table in ("credit_card_purchase_reversals", "credit_card_purchase_reversal_allocations"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY sfi_user_isolation ON {table}
            USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
            WITH CHECK (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
        """)


def downgrade() -> None:
    for table in ("credit_card_purchase_reversal_allocations", "credit_card_purchase_reversals"):
        op.execute(f"DROP POLICY IF EXISTS sfi_user_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_cc_purchase_reversal_alloc_invoice", table_name="credit_card_purchase_reversal_allocations")
    op.drop_table("credit_card_purchase_reversal_allocations")
    op.drop_table("credit_card_purchase_reversals")
    op.execute("DROP FUNCTION IF EXISTS sfi_reject_card_purchase_reversal_mutation()")
    op.drop_constraint(
        "uq_credit_card_installments_id_user_invoice",
        "credit_card_installments",
        type_="unique",
    )
