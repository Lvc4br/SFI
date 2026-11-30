# ruff: noqa: E501
"""Add fiscal XML documents and inventory tracking.

Revision ID: 0016_fiscal_inventory
Revises: 0015_debts_goals_patrimony
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0016_fiscal_inventory"
down_revision = "0015_debts_goals_patrimony"
branch_labels = None
depends_on = None

TENANT_TABLES = (
    "fiscal_documents",
    "inventory_products",
    "fiscal_document_items",
    "inventory_movements",
)


def upgrade() -> None:
    op.create_table(
        "inventory_products",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("normalized_name", sa.String(160), nullable=False),
        sa.Column("barcode", sa.String(32), nullable=True),
        sa.Column("unit", sa.String(12), nullable=False),
        sa.Column("on_hand_quantity", sa.Numeric(18, 4), nullable=False, server_default="0"),
        sa.Column("average_unit_cost", sa.Numeric(18, 4), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("id", "user_id", name="uq_inventory_products_id_user"),
        sa.UniqueConstraint("user_id", "barcode", name="uq_inventory_products_user_barcode"),
        sa.CheckConstraint("on_hand_quantity >= 0", name="ck_inventory_products_quantity_nonnegative"),
        sa.CheckConstraint("average_unit_cost >= 0", name="ck_inventory_products_cost_nonnegative"),
    )
    op.create_table(
        "fiscal_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("transaction_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("access_key", sa.String(44), nullable=False),
        sa.Column("document_number", sa.String(20), nullable=False),
        sa.Column("series", sa.String(10), nullable=False),
        sa.Column("issuer_name", sa.String(160), nullable=False),
        sa.Column("issuer_tax_id", sa.String(20), nullable=True),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("total_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="BRL"),
        sa.Column("xml_sha256", sa.String(64), nullable=False),
        sa.Column("status", sa.String(12), nullable=False, server_default="imported"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["transaction_id", "user_id"], ["transactions.id", "transactions.user_id"], name="fk_fiscal_documents_transaction_owner", ondelete="RESTRICT"),
        sa.UniqueConstraint("id", "user_id", name="uq_fiscal_documents_id_user"),
        sa.UniqueConstraint("user_id", "access_key", name="uq_fiscal_documents_access_key"),
        sa.UniqueConstraint("transaction_id", "user_id", name="uq_fiscal_documents_transaction"),
        sa.CheckConstraint("total_amount >= 0", name="ck_fiscal_documents_total_nonnegative"),
        sa.CheckConstraint("status IN ('imported','reviewed')", name="ck_fiscal_documents_status"),
    )
    op.create_table(
        "fiscal_document_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("item_number", sa.SmallInteger(), nullable=False),
        sa.Column("supplier_code", sa.String(60), nullable=True),
        sa.Column("barcode", sa.String(32), nullable=True),
        sa.Column("description", sa.String(160), nullable=False),
        sa.Column("ncm", sa.String(12), nullable=True),
        sa.Column("cfop", sa.String(8), nullable=True),
        sa.Column("unit", sa.String(12), nullable=False),
        sa.Column("quantity", sa.Numeric(18, 4), nullable=False),
        sa.Column("unit_price", sa.Numeric(18, 4), nullable=False),
        sa.Column("total_price", sa.Numeric(18, 2), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["document_id", "user_id"], ["fiscal_documents.id", "fiscal_documents.user_id"], name="fk_fiscal_document_items_document_owner", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["product_id", "user_id"], ["inventory_products.id", "inventory_products.user_id"], name="fk_fiscal_document_items_product_owner", ondelete="RESTRICT"),
        sa.UniqueConstraint("id", "user_id", name="uq_fiscal_document_items_id_user"),
        sa.UniqueConstraint("user_id", "document_id", "item_number", name="uq_fiscal_document_item_number"),
        sa.CheckConstraint("item_number > 0", name="ck_fiscal_document_item_number"),
        sa.CheckConstraint("quantity > 0", name="ck_fiscal_document_item_quantity_positive"),
        sa.CheckConstraint("unit_price >= 0 AND total_price >= 0", name="ck_fiscal_document_item_prices_nonnegative"),
    )
    op.create_table(
        "inventory_movements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document_item_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("movement_type", sa.String(16), nullable=False),
        sa.Column("quantity", sa.Numeric(18, 4), nullable=False),
        sa.Column("unit_cost", sa.Numeric(18, 4), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("idempotency_key", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["product_id", "user_id"], ["inventory_products.id", "inventory_products.user_id"], name="fk_inventory_movements_product_owner", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["document_item_id", "user_id"], ["fiscal_document_items.id", "fiscal_document_items.user_id"], name="fk_inventory_movements_document_item_owner", ondelete="RESTRICT"),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_inventory_movement_idempotency"),
        sa.UniqueConstraint("document_item_id", "user_id", name="uq_inventory_movement_document_item"),
        sa.CheckConstraint("movement_type IN ('purchase','consumption','adjustment')", name="ck_inventory_movement_type"),
        sa.CheckConstraint("quantity > 0", name="ck_inventory_movement_quantity_positive"),
        sa.CheckConstraint("unit_cost >= 0", name="ck_inventory_movement_cost_nonnegative"),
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
              fiscal_documents, inventory_products, fiscal_document_items,
              inventory_movements TO sfi_runtime;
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
