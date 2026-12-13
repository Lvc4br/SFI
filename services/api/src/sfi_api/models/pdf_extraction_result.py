import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    JSON,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from sfi_api.models.base import Base


class PdfExtractionResult(Base):
    """Bounded parser output awaiting explicit tenant-owned human review."""

    __tablename__ = "pdf_extraction_results"
    __table_args__ = (
        CheckConstraint("parser_schema_version = 1", name="ck_pdf_extraction_schema_version"),
        CheckConstraint(
            "jsonb_typeof(parser_output) = 'object'",
            name="ck_pdf_extraction_output_object",
        ).ddl_if(dialect="postgresql"),
        CheckConstraint(
            "parser_output ->> 'schema_version' = '1'",
            name="ck_pdf_extraction_output_version",
        ).ddl_if(dialect="postgresql"),
        CheckConstraint(
            "parser_output ->> 'status' = 'review_required'",
            name="ck_pdf_extraction_review_only",
        ).ddl_if(dialect="postgresql"),
        CheckConstraint(
            "length(COALESCE(parser_output ->> 'text', '')) <= 400000",
            name="ck_pdf_extraction_text_size",
        ).ddl_if(dialect="postgresql"),
        CheckConstraint(
            "retention_until > created_at AND retention_until <= created_at + interval '365 days'",
            name="ck_pdf_extraction_retention_window",
        ).ddl_if(dialect="postgresql"),
        CheckConstraint(
            "octet_length(parser_output::text) <= 2000000",
            name="ck_pdf_extraction_output_size",
        ).ddl_if(dialect="postgresql"),
        CheckConstraint(
            "review_status IN ('pending','accepted','rejected')",
            name="ck_pdf_extraction_review_status",
        ),
        CheckConstraint(
            "(review_status = 'pending' AND reviewed_at IS NULL) OR "
            "(review_status IN ('accepted','rejected') AND reviewed_at IS NOT NULL)",
            name="ck_pdf_extraction_review_timestamp",
        ),
        UniqueConstraint("job_id", name="uq_pdf_extraction_results_job"),
        Index("ix_pdf_extraction_results_user_created", "user_id", "created_at"),
        Index("ix_pdf_extraction_results_retention", "retention_until"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("worker_jobs.id", ondelete="RESTRICT"), nullable=False
    )
    private_object_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("private_objects.id", ondelete="RESTRICT"), nullable=False
    )
    parser_schema_version: Mapped[int] = mapped_column(Integer, nullable=False)
    parser_output: Mapped[dict[str, Any]] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"), nullable=False
    )
    review_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="pending", server_default="pending"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    retention_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
