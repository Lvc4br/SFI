"""Persist immutable, tenant-scoped external investment quote observations.

Revision ID: 0036_investment_quote_observations
Revises: 0035_instrument_mapping
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0036_investment_quote_observations"
down_revision = "0035_instrument_mapping"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_investment_instrument_mappings_id_user",
        "investment_instrument_mappings",
        ["id", "user_id"],
    )
    op.create_table(
        "investment_quote_observations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("position_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("instrument_mapping_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("provider", sa.String(40), nullable=False),
        sa.Column("provider_instrument_id", sa.String(120), nullable=False),
        sa.Column("symbol", sa.String(24), nullable=False),
        sa.Column("market", sa.String(60), nullable=False),
        sa.Column("asset_type", sa.String(20), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("unit_price", sa.Numeric(20, 8), nullable=False),
        sa.Column("market_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("price_kind", sa.String(16), nullable=False),
        sa.Column("adapter_version", sa.String(40), nullable=False),
        sa.Column("source_url", sa.String(500), nullable=True),
        sa.Column("quality", sa.String(20), nullable=False, server_default="valid"),
        sa.Column("is_sandbox", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("idempotency_key", sa.String(64), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["position_id", "user_id"],
            ["investment_positions.id", "investment_positions.user_id"],
            name="fk_investment_quote_observations_position_owner",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["instrument_mapping_id", "user_id"],
            ["investment_instrument_mappings.id", "investment_instrument_mappings.user_id"],
            name="fk_investment_quote_observations_mapping_owner",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "user_id", "provider", "provider_instrument_id", "market_timestamp",
            "price_kind", "currency",
            name="uq_investment_quote_observations_market_identity",
        ),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_investment_quote_observations_idempotency"),
        sa.CheckConstraint("unit_price > 0", name="ck_investment_quote_observations_price_positive"),
        sa.CheckConstraint("price_kind IN ('real_time','delayed','close','indicative')", name="ck_investment_quote_observations_price_kind"),
        sa.CheckConstraint("quality IN ('valid','stale','review_required')", name="ck_investment_quote_observations_quality"),
        sa.CheckConstraint("is_sandbox = false", name="ck_investment_quote_observations_not_sandbox"),
    )
    op.create_index(
        "ix_investment_quote_observations_position_market_time",
        "investment_quote_observations",
        ["user_id", "position_id", "market_timestamp"],
    )
    op.execute("ALTER TABLE investment_quote_observations ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE investment_quote_observations FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY sfi_user_isolation ON investment_quote_observations
        USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
        WITH CHECK (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
    """)
    op.execute("""
        CREATE OR REPLACE FUNCTION reject_investment_quote_observation_mutation()
        RETURNS trigger AS $$
        BEGIN
          RAISE EXCEPTION 'investment quote observations are immutable';
        END;
        $$ LANGUAGE plpgsql
    """)
    op.execute("""
        CREATE TRIGGER trg_investment_quote_observations_immutable
        BEFORE UPDATE OR DELETE ON investment_quote_observations
        FOR EACH ROW EXECUTE FUNCTION reject_investment_quote_observation_mutation()
    """)
    op.execute("""
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sfi_runtime') THEN
            GRANT SELECT, INSERT ON investment_quote_observations TO sfi_runtime;
          END IF;
        END
        $$
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_investment_quote_observations_immutable ON investment_quote_observations")
    op.execute("DROP FUNCTION IF EXISTS reject_investment_quote_observation_mutation()")
    op.execute("DROP POLICY IF EXISTS sfi_user_isolation ON investment_quote_observations")
    op.execute("ALTER TABLE investment_quote_observations NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE investment_quote_observations DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_investment_quote_observations_position_market_time", table_name="investment_quote_observations")
    op.drop_table("investment_quote_observations")
    op.drop_constraint(
        "uq_investment_instrument_mappings_id_user",
        "investment_instrument_mappings",
        type_="unique",
    )
