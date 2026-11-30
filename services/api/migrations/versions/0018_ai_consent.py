# ruff: noqa: E501
"""Add explicit consent for AI-assisted insights.

Revision ID: 0018_ai_consent
Revises: 0017_investments_indicators
"""
from alembic import op
import sqlalchemy as sa

revision = "0018_ai_consent"
down_revision = "0017_investments_indicators"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_ai_preferences",
        sa.Column("user_id", sa.UUID(), primary_key=True),
        sa.Column("data_sharing_consent", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("consented_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_insight_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
    )
    op.execute("ALTER TABLE user_ai_preferences ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE user_ai_preferences FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY sfi_user_isolation ON user_ai_preferences
        USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
        WITH CHECK (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
    """)
    op.execute("""
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sfi_runtime') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE ON user_ai_preferences TO sfi_runtime;
          END IF;
        END
        $$;
    """)


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS sfi_user_isolation ON user_ai_preferences")
    op.execute("ALTER TABLE user_ai_preferences NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE user_ai_preferences DISABLE ROW LEVEL SECURITY")
    op.drop_table("user_ai_preferences")
