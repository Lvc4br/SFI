"""Add pantry restock preferences and configurable in-app alerts.

Revision ID: 0026_pantry_restock_preferences
Revises: 0025_fiscal_catalog_prices
"""
from alembic import op
import sqlalchemy as sa

revision = "0026_pantry_restock_preferences"
down_revision = "0025_fiscal_catalog_prices"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "pantry_notification_preferences",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("low_stock_enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("expiry_enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("restock_enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("expiry_window_days", sa.Integer(), server_default="30", nullable=False),
        sa.Column("consumption_window_days", sa.Integer(), server_default="30", nullable=False),
        sa.Column("lead_time_days", sa.Integer(), server_default="7", nullable=False),
        sa.Column("target_stock_days", sa.Integer(), server_default="30", nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.CheckConstraint("expiry_window_days BETWEEN 1 AND 365", name="ck_pantry_notification_expiry_window"),
        sa.CheckConstraint("consumption_window_days BETWEEN 7 AND 180", name="ck_pantry_notification_consumption_window"),
        sa.CheckConstraint("lead_time_days BETWEEN 1 AND 90", name="ck_pantry_notification_lead_time"),
        sa.CheckConstraint("target_stock_days BETWEEN 1 AND 180", name="ck_pantry_notification_target_days"),
        sa.PrimaryKeyConstraint("user_id"),
    )
    op.execute(
        "ALTER TABLE pantry_notification_preferences ENABLE ROW LEVEL SECURITY"
    )
    op.execute(
        "ALTER TABLE pantry_notification_preferences FORCE ROW LEVEL SECURITY"
    )
    op.execute("""
        CREATE POLICY sfi_user_isolation ON pantry_notification_preferences
        USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
        WITH CHECK (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
    """)


def downgrade() -> None:
    op.execute(
        "DROP POLICY IF EXISTS sfi_user_isolation ON pantry_notification_preferences"
    )
    op.execute(
        "ALTER TABLE pantry_notification_preferences NO FORCE ROW LEVEL SECURITY"
    )
    op.execute(
        "ALTER TABLE pantry_notification_preferences DISABLE ROW LEVEL SECURITY"
    )
    op.drop_table("pantry_notification_preferences")
