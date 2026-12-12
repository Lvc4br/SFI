import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from sfi_api.models.base import Base


class WorkerJob(Base):
    """Metadata-only queue record; payload must contain opaque private-object references."""

    __tablename__ = "worker_jobs"
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_worker_jobs_user_idempotency"),
        CheckConstraint(
            "status IN ('queued','processing','succeeded','failed','cancelled')",
            name="ck_worker_jobs_status",
        ),
        CheckConstraint(
            "attempts >= 0 AND max_attempts BETWEEN 1 AND 20 AND attempts <= max_attempts",
            name="ck_worker_jobs_attempts",
        ),
        CheckConstraint(
            "(status = 'processing' AND locked_by IS NOT NULL AND locked_until IS NOT NULL AND lease_token IS NOT NULL) OR "
            "(status <> 'processing' AND locked_by IS NULL AND locked_until IS NULL AND lease_token IS NULL)",
            name="ck_worker_jobs_lease_state",
        ),
        CheckConstraint(
            "(status IN ('succeeded','failed','cancelled') AND finished_at IS NOT NULL) OR "
            "(status IN ('queued','processing') AND finished_at IS NULL)",
            name="ck_worker_jobs_finished_state",
        ),
        CheckConstraint(
            "length(task_type) > 0 AND length(idempotency_key) > 0",
            name="ck_worker_jobs_required_keys",
        ),
        CheckConstraint("length(request_hash) = 64", name="ck_worker_jobs_request_hash"),
        Index(
            "ix_worker_jobs_claimable",
            "available_at",
            "created_at",
            postgresql_where=text("status = 'queued'"),
        ),
        Index(
            "ix_worker_jobs_expired_leases",
            "locked_until",
            postgresql_where=text("status = 'processing'"),
        ),
        Index("ix_worker_jobs_user_created", "user_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    task_type: Mapped[str] = mapped_column(String(100), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"), nullable=False
    )
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="queued", server_default="queued"
    )
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=5, server_default="5")
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    locked_by: Mapped[str | None] = mapped_column(String(120))
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lease_token: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    last_error_code: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
