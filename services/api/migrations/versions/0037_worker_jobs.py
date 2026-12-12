"""Create a durable, tenant-scoped async worker queue.

Revision ID: 0037_worker_jobs
Revises: 0036_quote_observations
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0037_worker_jobs"
down_revision = "0036_quote_observations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "worker_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("task_type", sa.String(100), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="queued"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("locked_by", sa.String(120), nullable=True),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lease_token", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("last_error_code", sa.String(80), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_worker_jobs_user_idempotency"),
        sa.CheckConstraint(
            "status IN ('queued','processing','succeeded','failed','cancelled')",
            name="ck_worker_jobs_status",
        ),
        sa.CheckConstraint("attempts >= 0 AND max_attempts BETWEEN 1 AND 20 AND attempts <= max_attempts",
                           name="ck_worker_jobs_attempts"),
        sa.CheckConstraint(
            "(status = 'processing' AND locked_by IS NOT NULL AND locked_until IS NOT NULL AND lease_token IS NOT NULL) OR "
            "(status <> 'processing' AND locked_by IS NULL AND locked_until IS NULL AND lease_token IS NULL)",
            name="ck_worker_jobs_lease_state",
        ),
        sa.CheckConstraint(
            "(status IN ('succeeded','failed','cancelled') AND finished_at IS NOT NULL) OR "
            "(status IN ('queued','processing') AND finished_at IS NULL)",
            name="ck_worker_jobs_finished_state",
        ),
        sa.CheckConstraint("length(task_type) > 0 AND length(idempotency_key) > 0",
                           name="ck_worker_jobs_required_keys"),
        sa.CheckConstraint("length(request_hash) = 64", name="ck_worker_jobs_request_hash"),
    )
    op.create_index(
        "ix_worker_jobs_claimable",
        "worker_jobs",
        ["available_at", "created_at"],
        postgresql_where=sa.text("status = 'queued'"),
    )
    op.create_index(
        "ix_worker_jobs_expired_leases",
        "worker_jobs",
        ["locked_until"],
        postgresql_where=sa.text("status = 'processing'"),
    )
    op.create_index("ix_worker_jobs_user_created", "worker_jobs", ["user_id", "created_at"])
    op.execute("ALTER TABLE worker_jobs ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE worker_jobs FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY sfi_user_isolation ON worker_jobs
        USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
        WITH CHECK (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
    """)
    # The service-wide exception is deliberately confined to this metadata-only queue table.
    # The worker role receives no access to ledger, statement, or user-content tables.
    op.execute("""
        CREATE POLICY sfi_worker_queue_access ON worker_jobs
        USING (current_user = 'sfi_worker')
        WITH CHECK (current_user = 'sfi_worker')
    """)
    op.execute("""
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sfi_runtime') THEN
            GRANT SELECT, INSERT, UPDATE ON worker_jobs TO sfi_runtime;
          END IF;
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sfi_worker') THEN
            GRANT SELECT, UPDATE ON worker_jobs TO sfi_worker;
          END IF;
        END
        $$;
    """)


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS sfi_worker_queue_access ON worker_jobs")
    op.execute("DROP POLICY IF EXISTS sfi_user_isolation ON worker_jobs")
    op.execute("ALTER TABLE worker_jobs NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE worker_jobs DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_worker_jobs_user_created", table_name="worker_jobs")
    op.drop_index("ix_worker_jobs_expired_leases", table_name="worker_jobs")
    op.drop_index("ix_worker_jobs_claimable", table_name="worker_jobs")
    op.drop_table("worker_jobs")
