"""Persist bounded PDF extraction output for explicit human review.

Revision ID: 0039_pdf_extraction_results
Revises: 0038_private_objects
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0039_pdf_extraction_results"
down_revision = "0038_private_objects"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "pdf_extraction_results",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("job_id", postgresql.UUID(as_uuid=True), nullable=False, unique=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("private_object_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("lease_token", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("extracted_text", sa.Text(), nullable=False),
        sa.Column("char_count", sa.Integer(), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=False),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("parser_version", sa.String(80), nullable=False),
        sa.Column("parser_metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending_review"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["job_id"], ["worker_jobs.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["private_object_id"], ["private_objects.id"], ondelete="RESTRICT"),
        sa.CheckConstraint(
            "status IN ('pending_review', 'accepted', 'rejected')",
            name="ck_pdf_extraction_results_status",
        ),
        sa.CheckConstraint(
            "(status = 'pending_review' AND reviewed_at IS NULL) OR "
            "(status IN ('accepted', 'rejected') AND reviewed_at IS NOT NULL)",
            name="ck_pdf_extraction_results_review_state",
        ),
        sa.CheckConstraint("page_count BETWEEN 1 AND 500", name="ck_pdf_extraction_results_page_count"),
        sa.CheckConstraint(
            "char_count BETWEEN 0 AND 400000 AND char_count = length(extracted_text)",
            name="ck_pdf_extraction_results_char_count",
        ),
        sa.CheckConstraint("length(content_sha256) = 64", name="ck_pdf_extraction_results_sha256"),
        sa.CheckConstraint("octet_length(extracted_text) <= 1600000", name="ck_pdf_extraction_results_text_bytes"),
        sa.CheckConstraint("length(parser_metadata::text) <= 65536", name="ck_pdf_extraction_results_metadata_bytes"),
        sa.CheckConstraint(
            "length(parser_version) BETWEEN 1 AND 80",
            name="ck_pdf_extraction_results_parser_version",
        ),
    )
    op.create_index(
        "ix_pdf_extraction_results_user_created",
        "pdf_extraction_results",
        ["user_id", "created_at"],
    )
    op.execute("ALTER TABLE pdf_extraction_results ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pdf_extraction_results FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY sfi_user_isolation ON pdf_extraction_results
        USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
        WITH CHECK (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
    """)
    op.execute("""
        CREATE POLICY sfi_worker_result_insert ON pdf_extraction_results
        FOR INSERT
        WITH CHECK (
            current_user = 'sfi_worker'
            AND status = 'pending_review'
            AND reviewed_at IS NULL
            AND EXISTS (
                SELECT 1
                FROM worker_jobs AS job
                WHERE job.id = pdf_extraction_results.job_id
                  AND job.user_id = pdf_extraction_results.user_id
                  AND job.status = 'processing'
                  AND job.locked_until > now()
                  AND job.lease_token = pdf_extraction_results.lease_token
                  AND job.payload ->> 'private_object_id' = pdf_extraction_results.private_object_id::text
            )
            AND EXISTS (
                SELECT 1
                FROM private_objects AS object
                WHERE object.id = pdf_extraction_results.private_object_id
                  AND object.user_id = pdf_extraction_results.user_id
                  AND object.sha256 = pdf_extraction_results.content_sha256
                  AND object.deleted_at IS NULL
                  AND (object.expires_at IS NULL OR object.expires_at > now())
            )
        )
    """)
    connection = op.get_bind()
    runtime_exists = connection.execute(
        sa.text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sfi_runtime')")
    ).scalar()
    if runtime_exists:
        op.execute("GRANT SELECT ON pdf_extraction_results TO sfi_runtime")
        op.execute("GRANT UPDATE (status, reviewed_at) ON pdf_extraction_results TO sfi_runtime")
    worker_exists = connection.execute(
        sa.text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sfi_worker')")
    ).scalar()
    if worker_exists:
        op.execute("GRANT INSERT ON pdf_extraction_results TO sfi_worker")


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS sfi_worker_result_insert ON pdf_extraction_results")
    op.execute("DROP POLICY IF EXISTS sfi_user_isolation ON pdf_extraction_results")
    op.execute("ALTER TABLE pdf_extraction_results NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pdf_extraction_results DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_pdf_extraction_results_user_created", table_name="pdf_extraction_results")
    op.drop_table("pdf_extraction_results")
