import uuid
from datetime import datetime
from typing import Literal

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from sfi_api.models.base import Base


class PdfExtractionResult(Base):
    """Bounded PDF text extraction awaiting explicit user review."""

    __tablename__ = "pdf_extraction_results"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending_review', 'accepted', 'rejected')",
            name="ck_pdf_extraction_results_status",
        ),
        CheckConstraint(
            "(status = 'pending_review' AND reviewed_at IS NULL) OR "
            "(status IN ('accepted', 'rejected') AND reviewed_at IS NOT NULL)",
            name="ck_pdf_extraction_results_review_state",
        ),
        CheckConstraint("page_count BETWEEN 1 AND 500", name="ck_pdf_extraction_results_page_count"),
        CheckConstraint(
            "char_count BETWEEN 0 AND 400000 AND char_count = length(extracted_text)",
            name="ck_pdf_extraction_results_char_count",
        ),
        CheckConstraint("length(content_sha256) = 64", name="ck_pdf_extraction_results_sha256"),
        CheckConstraint(
            "length(extracted_text) <= 400000",
            name="ck_pdf_extraction_results_text_length",
        ),
        CheckConstraint(
            "length(CAST(parser_metadata AS TEXT)) <= 65536",
            name="ck_pdf_extraction_results_metadata_bytes",
        ),
        CheckConstraint("length(parser_version) BETWEEN 1 AND 80", name="ck_pdf_extraction_results_parser_version"),
        Index("ix_pdf_extraction_results_user_created", "user_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("worker_jobs.id", ondelete="RESTRICT"), nullable=False, unique=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    lease_token: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    private_object_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("private_objects.id", ondelete="RESTRICT"), nullable=False
    )
    extracted_text: Mapped[str] = mapped_column(Text, nullable=False)
    char_count: Mapped[int] = mapped_column(nullable=False)
    page_count: Mapped[int] = mapped_column(nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    parser_version: Mapped[str] = mapped_column(String(80), nullable=False)
    parser_metadata: Mapped[dict] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"), nullable=False, default=dict
    )
    status: Mapped[Literal["pending_review", "accepted", "rejected"]] = mapped_column(
        String(20), nullable=False, default="pending_review", server_default="pending_review"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
