"""Add tenant-scoped metadata for private objects.

Revision ID: 0038_private_objects
Revises: 0037_worker_jobs
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0038_private_objects"
down_revision = "0037_worker_jobs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "private_objects",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("object_key", sa.String(255), nullable=False, unique=True),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.CheckConstraint("size_bytes > 0", name="ck_private_objects_size_positive"),
        sa.CheckConstraint("length(sha256) = 64", name="ck_private_objects_sha256"),
        sa.CheckConstraint("content_type = 'application/pdf'", name="ck_private_objects_pdf_only"),
    )
    op.create_index("ix_private_objects_user_created", "private_objects", ["user_id", "created_at"])
    op.create_index("ix_private_objects_expiration", "private_objects", ["expires_at"])
    op.execute("ALTER TABLE private_objects ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE private_objects FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY sfi_user_isolation ON private_objects
        USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
        WITH CHECK (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
    """)
    connection = op.get_bind()
    runtime_exists = connection.execute(
        sa.text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sfi_runtime')")
    ).scalar()
    if runtime_exists:
        op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON private_objects TO sfi_runtime")
    worker_exists = connection.execute(
        sa.text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sfi_worker')")
    ).scalar()
    if worker_exists:
        op.execute("GRANT SELECT ON private_objects TO sfi_worker")
    op.execute("""
        CREATE POLICY sfi_worker_active_job_object_read ON private_objects
        FOR SELECT
        USING (
            current_user = 'sfi_worker'
            AND EXISTS (
                SELECT 1
                FROM worker_jobs AS job
                WHERE job.user_id = private_objects.user_id
                  AND job.status = 'processing'
                  AND job.locked_until > now()
                  AND job.payload ->> 'private_object_id' = private_objects.id::text
            )
        )
    """)


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS sfi_user_isolation ON private_objects")
    op.execute("ALTER TABLE private_objects NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE private_objects DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_private_objects_expiration", table_name="private_objects")
    op.drop_index("ix_private_objects_user_created", table_name="private_objects")
    op.drop_table("private_objects")
