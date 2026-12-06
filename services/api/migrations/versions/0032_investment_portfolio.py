"""Add tenant-scoped investment positions and valuation history.

Revision ID: 0032_investment_portfolio
Revises: 0031_fiscal_return_reviews
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0032_investment_portfolio"
down_revision = "0031_fiscal_return_reviews"
branch_labels = None
depends_on = None


TENANT_TABLES = ("investment_positions", "investment_valuations")


def _enable_rls(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(f"""
        CREATE POLICY sfi_user_isolation ON {table}
        USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
        WITH CHECK (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
    """)
    op.execute(f"""
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sfi_runtime') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO sfi_runtime;
          END IF;
        END
        $$;
    """)


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_patrimony_items_id_user", "patrimony_items", ["id", "user_id"]
    )
    op.create_table(
        "investment_positions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("patrimony_item_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("symbol", sa.String(24), nullable=True),
        sa.Column("asset_type", sa.String(20), nullable=False),
        sa.Column("market", sa.String(60), nullable=True),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("quantity", sa.Numeric(24, 8), nullable=False),
        sa.Column("average_cost_unit", sa.Numeric(20, 8), nullable=False),
        sa.Column("current_price_unit", sa.Numeric(20, 8), nullable=False),
        sa.Column("price_date", sa.Date(), nullable=False),
        sa.Column("price_source", sa.String(100), nullable=False),
        sa.Column("price_source_url", sa.String(500), nullable=True),
        sa.Column("notes", sa.String(500), nullable=True),
        sa.Column("idempotency_key", sa.String(100), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["patrimony_item_id", "user_id"],
            ["patrimony_items.id", "patrimony_items.user_id"],
            name="fk_investment_positions_patrimony_owner",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("id", "user_id", name="uq_investment_positions_id_user"),
        sa.UniqueConstraint("user_id", "patrimony_item_id", name="uq_investment_positions_patrimony"),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_investment_positions_idempotency"),
        sa.CheckConstraint("quantity > 0", name="ck_investment_positions_quantity_positive"),
        sa.CheckConstraint("average_cost_unit >= 0", name="ck_investment_positions_cost_nonnegative"),
        sa.CheckConstraint("current_price_unit >= 0", name="ck_investment_positions_price_nonnegative"),
        sa.CheckConstraint(
            "asset_type IN ('stock','etf','reit','fixed_income','fund','crypto','other')",
            name="ck_investment_positions_asset_type",
        ),
    )
    op.create_index(
        "ix_investment_positions_user_asset_type",
        "investment_positions",
        ["user_id", "asset_type"],
    )
    op.create_table(
        "investment_valuations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("position_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("unit_price", sa.Numeric(20, 8), nullable=False),
        sa.Column("price_date", sa.Date(), nullable=False),
        sa.Column("source", sa.String(100), nullable=False),
        sa.Column("source_url", sa.String(500), nullable=True),
        sa.Column("idempotency_key", sa.String(100), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["position_id", "user_id"],
            ["investment_positions.id", "investment_positions.user_id"],
            name="fk_investment_valuations_position_owner",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("id", "user_id", name="uq_investment_valuations_id_user"),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_investment_valuations_idempotency"),
        sa.CheckConstraint("unit_price >= 0", name="ck_investment_valuations_price_nonnegative"),
    )
    op.create_index(
        "ix_investment_valuations_user_position_date",
        "investment_valuations",
        ["user_id", "position_id", "price_date"],
    )
    for table in TENANT_TABLES:
        _enable_rls(table)


def downgrade() -> None:
    for table in reversed(TENANT_TABLES):
        op.execute(f"DROP POLICY IF EXISTS sfi_user_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
    op.drop_table("investment_valuations")
    op.drop_index("ix_investment_positions_user_asset_type", table_name="investment_positions")
    op.drop_table("investment_positions")
    op.drop_constraint("uq_patrimony_items_id_user", "patrimony_items", type_="unique")
