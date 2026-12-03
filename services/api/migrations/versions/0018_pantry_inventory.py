"""Add pantry inventory lots and idempotent stock movements.

Revision ID: 0018_pantry_inventory
Revises: 0017_fiscal_documents
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0018_pantry_inventory"
down_revision = "0017_fiscal_documents"
branch_labels = None
depends_on = None

TENANT_TABLES = (
    "pantry_products",
    "pantry_lots",
    "pantry_operations",
    "pantry_movements",
)


def upgrade() -> None:
    op.create_table(
        "pantry_products",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("base_unit", sa.String(2), nullable=False),
        sa.Column("minimum_quantity", sa.Numeric(14, 3), nullable=False, server_default="0"),
        sa.Column("location", sa.String(80), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("id", "user_id", name="uq_pantry_products_id_user"),
        sa.CheckConstraint("minimum_quantity >= 0", name="ck_pantry_products_minimum_nonnegative"),
        sa.CheckConstraint("base_unit IN ('un','kg','g','l','ml')", name="ck_pantry_products_unit"),
    )
    op.create_index(
        "ix_pantry_products_user_active_name",
        "pantry_products",
        ["user_id", "is_active", "name"],
    )
    op.create_table(
        "pantry_lots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("lot_code", sa.String(60), nullable=True),
        sa.Column("expires_on", sa.Date(), nullable=True),
        sa.Column("quantity_remaining", sa.Numeric(14, 3), nullable=False),
        sa.Column("unit_cost", sa.Numeric(18, 4), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["product_id", "user_id"],
            ["pantry_products.id", "pantry_products.user_id"],
            name="fk_pantry_lots_product_owner",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("id", "user_id", name="uq_pantry_lots_id_user"),
        sa.UniqueConstraint("id", "product_id", "user_id", name="uq_pantry_lots_id_product_user"),
        sa.CheckConstraint("quantity_remaining >= 0", name="ck_pantry_lots_quantity_nonnegative"),
        sa.CheckConstraint("unit_cost IS NULL OR unit_cost >= 0", name="ck_pantry_lots_cost_nonnegative"),
    )
    op.create_index(
        "ix_pantry_lots_user_product_expiry",
        "pantry_lots",
        ["user_id", "product_id", "expires_on"],
    )
    op.create_table(
        "pantry_operations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("operation_type", sa.String(3), nullable=False),
        sa.Column("idempotency_key", sa.String(100), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("quantity", sa.Numeric(14, 3), nullable=False),
        sa.Column("note", sa.String(240), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["product_id", "user_id"],
            ["pantry_products.id", "pantry_products.user_id"],
            name="fk_pantry_operations_product_owner",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("id", "user_id", name="uq_pantry_operations_id_user"),
        sa.UniqueConstraint("id", "product_id", "user_id", name="uq_pantry_operations_id_product_user"),
        sa.CheckConstraint("quantity > 0", name="ck_pantry_operations_quantity_positive"),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_pantry_operations_user_key"),
        sa.CheckConstraint("operation_type IN ('in','out')", name="ck_pantry_operations_type"),
    )
    op.create_index(
        "ix_pantry_operations_user_created",
        "pantry_operations",
        ["user_id", "created_at"],
    )
    op.create_table(
        "pantry_movements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("operation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("lot_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("quantity_delta", sa.Numeric(14, 3), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["operation_id", "product_id", "user_id"],
            ["pantry_operations.id", "pantry_operations.product_id", "pantry_operations.user_id"],
            name="fk_pantry_movements_operation_owner",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["product_id", "user_id"],
            ["pantry_products.id", "pantry_products.user_id"],
            name="fk_pantry_movements_product_owner",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["lot_id", "product_id", "user_id"],
            ["pantry_lots.id", "pantry_lots.product_id", "pantry_lots.user_id"],
            name="fk_pantry_movements_lot_owner",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("id", "user_id", name="uq_pantry_movements_id_user"),
        sa.CheckConstraint("quantity_delta <> 0", name="ck_pantry_movements_nonzero"),
    )
    op.create_index(
        "ix_pantry_movements_user_product_created",
        "pantry_movements",
        ["user_id", "product_id", "created_at"],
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
              pantry_products, pantry_lots, pantry_operations, pantry_movements
              TO sfi_runtime;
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
