"""Allow the worker to remove expired private PDF objects safely.

Revision ID: 0040_private_obj_expiry
Revises: 0039_pdf_extraction_results
"""
from alembic import op
import sqlalchemy as sa

revision = "0040_private_obj_expiry"
down_revision = "0039_pdf_extraction_results"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE POLICY sfi_worker_expired_object_cleanup_read
        ON private_objects
        FOR SELECT
        USING (
            current_user = 'sfi_worker'
            AND deleted_at IS NULL
            AND expires_at IS NOT NULL
            AND expires_at <= now()
            AND NOT EXISTS (
                SELECT 1
                FROM worker_jobs AS job
                WHERE job.user_id = private_objects.user_id
                  AND job.payload ->> 'private_object_id' = private_objects.id::text
                  AND job.status IN ('queued', 'processing')
            )
        )
    """)
    op.execute("""
        CREATE POLICY sfi_worker_expired_object_cleanup_deleted_read
        ON private_objects
        FOR SELECT
        USING (
            current_user = 'sfi_worker'
            AND deleted_at IS NOT NULL
            AND expires_at IS NOT NULL
            AND expires_at <= now()
            AND NOT EXISTS (
                SELECT 1
                FROM worker_jobs AS job
                WHERE job.user_id = private_objects.user_id
                  AND job.payload ->> 'private_object_id' = private_objects.id::text
                  AND job.status IN ('queued', 'processing')
            )
        )
    """)
    op.execute("""
        CREATE POLICY sfi_worker_expired_object_cleanup_update
        ON private_objects
        FOR UPDATE
        USING (
            current_user = 'sfi_worker'
            AND deleted_at IS NULL
            AND expires_at IS NOT NULL
            AND expires_at <= now()
            AND NOT EXISTS (
                SELECT 1
                FROM worker_jobs AS job
                WHERE job.user_id = private_objects.user_id
                  AND job.payload ->> 'private_object_id' = private_objects.id::text
                  AND job.status IN ('queued', 'processing')
            )
        )
        WITH CHECK (deleted_at IS NOT NULL)
    """)
    worker_exists = op.get_bind().execute(
        sa.text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sfi_worker')")
    ).scalar()
    if worker_exists:
        op.execute("GRANT UPDATE (deleted_at) ON private_objects TO sfi_worker")


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS sfi_worker_expired_object_cleanup_update ON private_objects")
    op.execute("DROP POLICY IF EXISTS sfi_worker_expired_object_cleanup_deleted_read ON private_objects")
    op.execute("DROP POLICY IF EXISTS sfi_worker_expired_object_cleanup_read ON private_objects")
    worker_exists = op.get_bind().execute(
        sa.text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sfi_worker')")
    ).scalar()
    if worker_exists:
        op.execute("REVOKE UPDATE (deleted_at) ON private_objects FROM sfi_worker")
