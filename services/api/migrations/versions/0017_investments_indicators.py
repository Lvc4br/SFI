# ruff: noqa: E501
"""Add investment ledger and economic indicators.

Revision ID: 0017_investments_indicators
Revises: 0016_fiscal_inventory
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0017_investments_indicators"
down_revision = "0016_fiscal_inventory"
branch_labels = None
depends_on = None

TENANT_TABLES = (
    "investment_assets",
    "investment_transactions",
    "market_quotes",
    "economic_indicators",
)


def upgrade() -> None:
    op.create_table(
        "investment_assets",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("symbol", sa.String(24), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("asset_type", sa.String(16), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="BRL"),
        sa.Column("quantity", sa.Numeric(20, 8), nullable=False, server_default="0"),
        sa.Column("average_cost", sa.Numeric(20, 8), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("id", "user_id", name="uq_investment_assets_id_user"),
        sa.UniqueConstraint("user_id", "symbol", name="uq_investment_assets_user_symbol"),
        sa.CheckConstraint("asset_type IN ('stock','etf','reit','bond','fund','crypto','other')", name="ck_investment_assets_type"),
        sa.CheckConstraint("quantity >= 0", name="ck_investment_assets_quantity_nonnegative"),
        sa.CheckConstraint("average_cost >= 0", name="ck_investment_assets_cost_nonnegative"),
    )
    op.create_table(
        "investment_transactions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("asset_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("account_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ledger_transaction_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("transaction_type", sa.String(8), nullable=False),
        sa.Column("quantity", sa.Numeric(20, 8), nullable=False),
        sa.Column("unit_price", sa.Numeric(20, 8), nullable=False),
        sa.Column("fees", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("total_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("realized_gain", sa.Numeric(18, 2), nullable=True),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("idempotency_key", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["asset_id", "user_id"], ["investment_assets.id", "investment_assets.user_id"], name="fk_investment_transactions_asset_owner", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["account_id", "user_id"], ["accounts.id", "accounts.user_id"], name="fk_investment_transactions_account_owner", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["ledger_transaction_id", "user_id"], ["transactions.id", "transactions.user_id"], name="fk_investment_transactions_ledger_owner", ondelete="RESTRICT"),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_investment_transaction_idempotency"),
        sa.UniqueConstraint("ledger_transaction_id", "user_id", name="uq_investment_transaction_ledger"),
        sa.CheckConstraint("transaction_type IN ('buy','sell')", name="ck_investment_transaction_type"),
        sa.CheckConstraint("quantity > 0", name="ck_investment_transaction_quantity_positive"),
        sa.CheckConstraint("unit_price > 0 AND fees >= 0 AND total_amount > 0", name="ck_investment_transaction_amounts"),
    )
    op.create_table(
        "market_quotes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("asset_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("price", sa.Numeric(20, 8), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("source", sa.String(80), nullable=False),
        sa.Column("as_of", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["asset_id", "user_id"], ["investment_assets.id", "investment_assets.user_id"], name="fk_market_quotes_asset_owner", ondelete="RESTRICT"),
        sa.UniqueConstraint("user_id", "asset_id", "as_of", name="uq_market_quote_timestamp"),
        sa.CheckConstraint("price > 0", name="ck_market_quote_price_positive"),
    )
    op.create_table(
        "economic_indicators",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("indicator_code", sa.String(32), nullable=False),
        sa.Column("indicator_name", sa.String(100), nullable=False),
        sa.Column("value", sa.Numeric(20, 8), nullable=False),
        sa.Column("unit", sa.String(24), nullable=False),
        sa.Column("reference_date", sa.Date(), nullable=False),
        sa.Column("source", sa.String(80), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("user_id", "indicator_code", "reference_date", name="uq_economic_indicator_reference"),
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
              investment_assets, investment_transactions, market_quotes,
              economic_indicators TO sfi_runtime;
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
