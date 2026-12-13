import uuid
from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Index, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from sfi_api.models.base import Base


class PrivateObject(Base):
    """Tenant-owned metadata for an object stored outside the public web root."""

    __tablename__ = "private_objects"
    __table_args__ = (
        CheckConstraint("size_bytes > 0", name="ck_private_objects_size_positive"),
        CheckConstraint("length(sha256) = 64", name="ck_private_objects_sha256"),
        CheckConstraint("content_type = 'application/pdf'", name="ck_private_objects_pdf_only"),
        Index("ix_private_objects_user_created", "user_id", "created_at"),
        Index("ix_private_objects_expiration", "expires_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    object_key: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
