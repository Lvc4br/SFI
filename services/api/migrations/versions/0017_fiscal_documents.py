"""Add NF-e fiscal document intake and review.

Revision ID: 0017_fiscal_documents
Revises: 0016_bank_reconciliation
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0017_fiscal_documents"
down_revision = "0016_bank_reconciliation"
branch_labels = None
depends_on = None

TENANT_TABLES = ("fiscal_documents", "fiscal_document_items")


def upgrade() -> None:
    op.create_table(
        "fiscal_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("access_key", sa.String(44), nullable=False),
        sa.Column("document_model", sa.String(2), nullable=False),
        sa.Column("authorization_status", sa.String(3), nullable=True),
        sa.Column("xml_sha256", sa.String(64), nullable=False),
        sa.Column("file_name", sa.String(180), nullable=False),
        sa.Column("raw_xml", sa.Text(), nullable=False),
        sa.Column("issuer_name", sa.String(180), nullable=False),
        sa.Column("issuer_tax_id", sa.String(14), nullable=True),
        sa.Column("recipient_name", sa.String(180), nullable=True),
        sa.Column("recipient_tax_id", sa.String(14), nullable=True),
        sa.Column("document_number", sa.String(12), nullable=False),
        sa.Column("series", sa.String(4), nullable=True),
        sa.Column("issue_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("total_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="BRL"),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending_review"),
        sa.Column("transaction_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("transaction_type", sa.String(10), nullable=True),
        sa.Column("review_note", sa.String(500), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["transaction_id", "user_id"], ["transactions.id", "transactions.user_id"],
            name="fk_fiscal_documents_transaction_owner", ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("id", "user_id", name="uq_fiscal_documents_id_user"),
        sa.UniqueConstraint("user_id", "access_key", name="uq_fiscal_documents_access_key"),
        sa.UniqueConstraint("user_id", "xml_sha256", name="uq_fiscal_documents_xml_hash"),
        sa.UniqueConstraint("transaction_id", name="uq_fiscal_documents_transaction"),
        sa.CheckConstraint("total_amount > 0", name="ck_fiscal_documents_total_positive"),
        sa.CheckConstraint("document_model IN ('55','65')", name="ck_fiscal_documents_model"),
        sa.CheckConstraint("authorization_status IS NULL OR authorization_status IN ('100','150')", name="ck_fiscal_documents_authorization_status"),
        sa.CheckConstraint("status IN ('pending_review','confirmed','rejected')", name="ck_fiscal_documents_status"),
        sa.CheckConstraint(
            "(status = 'confirmed' AND transaction_id IS NOT NULL) OR "
            "(status <> 'confirmed' AND transaction_id IS NULL)",
            name="ck_fiscal_documents_confirmation_state",
        ),
        sa.CheckConstraint(
            "transaction_type IS NULL OR transaction_type IN ('income','expense')",
            name="ck_fiscal_documents_transaction_type",
        ),
    )
    op.create_table(
        "fiscal_document_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("line_number", sa.Integer(), nullable=False),
        sa.Column("product_code", sa.String(60), nullable=True),
        sa.Column("description", sa.String(240), nullable=False),
        sa.Column("ncm", sa.String(8), nullable=True),
        sa.Column("cfop", sa.String(4), nullable=True),
        sa.Column("unit", sa.String(8), nullable=True),
        sa.Column("quantity", sa.Numeric(28, 4), nullable=False),
        sa.Column("unit_price", sa.Numeric(28, 10), nullable=False),
        sa.Column("total_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["document_id", "user_id"], ["fiscal_documents.id", "fiscal_documents.user_id"],
            name="fk_fiscal_document_items_document_owner", ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("id", "user_id", name="uq_fiscal_document_items_id_user"),
        sa.UniqueConstraint("document_id", "line_number", name="uq_fiscal_document_items_line"),
        sa.CheckConstraint("line_number > 0", name="ck_fiscal_document_items_line_positive"),
        sa.CheckConstraint("quantity > 0", name="ck_fiscal_document_items_quantity_positive"),
        sa.CheckConstraint("unit_price >= 0", name="ck_fiscal_document_items_unit_price_nonnegative"),
        sa.CheckConstraint("total_amount >= 0", name="ck_fiscal_document_items_total_nonnegative"),
    )
    op.create_index(
        "ix_fiscal_documents_user_status_created",
        "fiscal_documents", ["user_id", "status", "created_at"],
    )
    op.create_index(
        "ix_fiscal_document_items_user_document",
        "fiscal_document_items", ["user_id", "document_id"],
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
              fiscal_documents, fiscal_document_items TO sfi_runtime;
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
