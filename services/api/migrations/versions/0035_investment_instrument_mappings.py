"""Add tenant-scoped, explicitly confirmed investment instrument mappings.

Revision ID: 0035_investment_instrument_mappings
Revises: 0034_investment_tracking
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0035_investment_instrument_mappings"
down_revision = "0034_investment_tracking"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "investment_instrument_mappings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("position_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("provider", sa.String(40), nullable=False),
        sa.Column("provider_instrument_id", sa.String(120), nullable=False),
        sa.Column("symbol", sa.String(24), nullable=False),
        sa.Column("market", sa.String(60), nullable=False),
        sa.Column("asset_type", sa.String(20), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("match_method", sa.String(20), nullable=False),
        sa.Column("status", sa.String(12), nullable=False, server_default="candidate"),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["position_id", "user_id"],
            ["investment_positions.id", "investment_positions.user_id"],
            name="fk_investment_instrument_mappings_position_owner",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "user_id", "provider", "provider_instrument_id",
            name="uq_investment_instrument_mappings_provider_identity",
        ),
        sa.CheckConstraint(
            "status IN ('candidate','confirmed','rejected')",
            name="ck_investment_instrument_mappings_status",
        ),
        sa.CheckConstraint(
            "match_method IN ('symbol_market','manual_review')",
            name="ck_investment_instrument_mappings_match_method",
        ),
    )
    op.create_index(
        "ix_investment_instrument_mappings_user_position",
        "investment_instrument_mappings",
        ["user_id", "position_id"],
    )
    op.create_index(
        "uq_investment_instrument_mappings_confirmed_position_provider",
        "investment_instrument_mappings",
        ["user_id", "position_id", "provider"],
        unique=True,
        postgresql_where=sa.text("status = 'confirmed'"),
    )
    op.execute("ALTER TABLE investment_instrument_mappings ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE investment_instrument_mappings FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY sfi_user_isolation ON investment_instrument_mappings
        USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
        WITH CHECK (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
    """)
    op.execute("""
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sfi_runtime') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE
            ON investment_instrument_mappings TO sfi_runtime;
          END IF;
        END
        $$;
    """)


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS sfi_user_isolation ON investment_instrument_mappings")
    op.execute("ALTER TABLE investment_instrument_mappings NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE investment_instrument_mappings DISABLE ROW LEVEL SECURITY")
    op.drop_index(
        "uq_investment_instrument_mappings_confirmed_position_provider",
        table_name="investment_instrument_mappings",
    )
    op.drop_index(
        "ix_investment_instrument_mappings_user_position",
        table_name="investment_instrument_mappings",
    )
    op.drop_table("investment_instrument_mappings")
