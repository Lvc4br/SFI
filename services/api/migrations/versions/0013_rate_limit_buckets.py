"""Create shared API rate limit buckets.

Revision ID: 0013_rate_limit_buckets
Revises: 0012_password_reset_tokens
"""

from alembic import op
import sqlalchemy as sa

revision = "0013_rate_limit_buckets"
down_revision = "0012_password_reset_tokens"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "rate_limit_buckets",
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("hits", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "hits > 0",
            name="ck_rate_limit_buckets_hits_positive",
        ),
        sa.PrimaryKeyConstraint(
            "key_hash",
            "window_start",
            name="pk_rate_limit_buckets",
        ),
    )
    op.create_index(
        "ix_rate_limit_buckets_expires_at",
        "rate_limit_buckets",
        ["expires_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_rate_limit_buckets_expires_at",
        table_name="rate_limit_buckets",
    )
    op.drop_table("rate_limit_buckets")
