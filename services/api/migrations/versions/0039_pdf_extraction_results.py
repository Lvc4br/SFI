"""Persist bounded PDF parser results for explicit human review.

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
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("job_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("private_object_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("parser_schema_version", sa.Integer(), nullable=False),
        sa.Column("parser_output", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("review_status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("retention_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["job_id"], ["worker_jobs.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["private_object_id"], ["private_objects.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("job_id", name="uq_pdf_extraction_results_job"),
        sa.CheckConstraint("parser_schema_version = 1", name="ck_pdf_extraction_schema_version"),
        sa.CheckConstraint("jsonb_typeof(parser_output) = 'object'", name="ck_pdf_extraction_output_object"),
        sa.CheckConstraint("parser_output ->> 'schema_version' = '1'", name="ck_pdf_extraction_output_version"),
        sa.CheckConstraint("parser_output ->> 'status' = 'review_required'", name="ck_pdf_extraction_review_only"),
        sa.CheckConstraint("length(COALESCE(parser_output ->> 'text', '')) <= 400000", name="ck_pdf_extraction_text_size"),
        sa.CheckConstraint("retention_until > created_at AND retention_until <= created_at + interval '365 days'", name="ck_pdf_extraction_retention_window"),
        sa.CheckConstraint("octet_length(parser_output::text) <= 2000000", name="ck_pdf_extraction_output_size"),
        sa.CheckConstraint("review_status IN ('pending','accepted','rejected')", name="ck_pdf_extraction_review_status"),
        sa.CheckConstraint(
            "(review_status = 'pending' AND reviewed_at IS NULL) OR "
            "(review_status IN ('accepted','rejected') AND reviewed_at IS NOT NULL)",
            name="ck_pdf_extraction_review_timestamp",
        ),
    )
    op.create_index(
        "ix_pdf_extraction_results_user_created",
        "pdf_extraction_results",
        ["user_id", "created_at"],
    )
    op.create_index(
        "ix_pdf_extraction_results_retention",
        "pdf_extraction_results",
        ["retention_until"],
    )
    op.execute("ALTER TABLE pdf_extraction_results ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pdf_extraction_results FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY sfi_user_isolation ON pdf_extraction_results
        FOR SELECT
        USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
    """)
    op.execute("""
        CREATE POLICY sfi_worker_active_job_insert ON pdf_extraction_results
        FOR INSERT
        WITH CHECK (
            current_user = 'sfi_worker'
            AND review_status = 'pending'
            AND reviewed_at IS NULL
            AND EXISTS (
                SELECT 1
                FROM worker_jobs AS job
                JOIN private_objects AS object
                  ON object.id = pdf_extraction_results.private_object_id
                 AND object.user_id = pdf_extraction_results.user_id
                WHERE job.id = pdf_extraction_results.job_id
                  AND job.user_id = pdf_extraction_results.user_id
                  AND job.status = 'processing'
                  AND job.locked_until > now()
                  AND job.payload ->> 'private_object_id' = object.id::text
            )
        )
    """)
    connection = op.get_bind()
    runtime_exists = connection.execute(
        sa.text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sfi_runtime')")
    ).scalar()
    if runtime_exists:
        op.execute("GRANT SELECT ON pdf_extraction_results TO sfi_runtime")
    worker_exists = connection.execute(
        sa.text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sfi_worker')")
    ).scalar()
    if worker_exists:
        op.execute("GRANT INSERT ON pdf_extraction_results TO sfi_worker")


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS sfi_worker_active_job_insert ON pdf_extraction_results")
    op.execute("DROP POLICY IF EXISTS sfi_user_isolation ON pdf_extraction_results")
    op.execute("ALTER TABLE pdf_extraction_results NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pdf_extraction_results DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_pdf_extraction_results_retention", table_name="pdf_extraction_results")
    op.drop_index("ix_pdf_extraction_results_user_created", table_name="pdf_extraction_results")
    op.drop_table("pdf_extraction_results")
