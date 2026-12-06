"""Create tenant-scoped ledger for reviewed fiscal returns.

Revision ID: 0031_fiscal_return_reviews
Revises: 0030_fiscal_return_reference
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0031_fiscal_return_reviews"
down_revision = "0030_fiscal_return_reference"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "fiscal_return_reviews",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("return_document_item_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("original_document_item_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("original_operation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("target_lot_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("decision", sa.String(12), nullable=False),
        sa.Column("quantity", sa.Numeric(14, 3), nullable=False),
        sa.Column("input_quantity", sa.Numeric(28, 4), nullable=False),
        sa.Column("input_unit", sa.String(2), nullable=False),
        sa.Column("idempotency_key", sa.String(100), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("resolution_hash", sa.String(64), nullable=True),
        sa.Column("review_note", sa.String(240), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["return_document_item_id", "user_id"],
            ["fiscal_document_items.id", "fiscal_document_items.user_id"],
            name="fk_fiscal_return_reviews_return_item_owner",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["original_document_item_id", "user_id"],
            ["fiscal_document_items.id", "fiscal_document_items.user_id"],
            name="fk_fiscal_return_reviews_original_item_owner",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["original_operation_id", "product_id", "user_id"],
            ["pantry_operations.id", "pantry_operations.product_id", "pantry_operations.user_id"],
            name="fk_fiscal_return_reviews_operation_owner",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["product_id", "user_id"],
            ["pantry_products.id", "pantry_products.user_id"],
            name="fk_fiscal_return_reviews_product_owner",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["target_lot_id", "product_id", "user_id"],
            ["pantry_lots.id", "pantry_lots.product_id", "pantry_lots.user_id"],
            name="fk_fiscal_return_reviews_target_lot_owner",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("id", "user_id", name="uq_fiscal_return_reviews_id_user"),
        sa.UniqueConstraint(
            "user_id", "return_document_item_id",
            name="uq_fiscal_return_reviews_return_item_user",
        ),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_fiscal_return_reviews_user_key"),
        sa.CheckConstraint("quantity > 0", name="ck_fiscal_return_reviews_quantity_positive"),
        sa.CheckConstraint("input_quantity > 0", name="ck_fiscal_return_reviews_input_quantity_positive"),
        sa.CheckConstraint("input_unit IN ('un','kg','g','l','ml')", name="ck_fiscal_return_reviews_input_unit"),
        sa.CheckConstraint("decision IN ('quarantined','restocked','discarded')", name="ck_fiscal_return_reviews_decision"),
        sa.CheckConstraint(
            "(decision = 'restocked' AND target_lot_id IS NOT NULL) OR "
            "(decision <> 'restocked' AND target_lot_id IS NULL)",
            name="ck_fiscal_return_reviews_target_lot",
        ),
        sa.CheckConstraint(
            "(decision = 'quarantined' AND resolved_at IS NULL) OR "
            "(decision <> 'quarantined' AND resolved_at IS NOT NULL)",
            name="ck_fiscal_return_reviews_resolution_state",
        ),
    )
    op.create_index(
        "ix_fiscal_return_reviews_user_original_operation",
        "fiscal_return_reviews",
        ["user_id", "original_operation_id"],
    )
    op.execute("ALTER TABLE fiscal_return_reviews ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE fiscal_return_reviews FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY sfi_user_isolation ON fiscal_return_reviews
        USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
        WITH CHECK (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
    """)
    op.execute("""
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sfi_runtime') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE ON fiscal_return_reviews TO sfi_runtime;
          END IF;
        END
        $$;
    """)


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS sfi_user_isolation ON fiscal_return_reviews")
    op.execute("ALTER TABLE fiscal_return_reviews NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE fiscal_return_reviews DISABLE ROW LEVEL SECURITY")
    op.drop_index(
        "ix_fiscal_return_reviews_user_original_operation",
        table_name="fiscal_return_reviews",
    )
    op.drop_table("fiscal_return_reviews")
