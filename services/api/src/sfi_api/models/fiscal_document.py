import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from sfi_api.models.base import Base


class FiscalDocument(Base):
    __tablename__ = "fiscal_documents"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_fiscal_documents_id_user"),
        UniqueConstraint("user_id", "access_key", name="uq_fiscal_documents_access_key"),
        UniqueConstraint("user_id", "xml_sha256", name="uq_fiscal_documents_xml_hash"),
        UniqueConstraint("transaction_id", name="uq_fiscal_documents_transaction"),
        ForeignKeyConstraint(
            ["transaction_id", "user_id"],
            ["transactions.id", "transactions.user_id"],
            name="fk_fiscal_documents_transaction_owner",
            ondelete="RESTRICT",
        ),
        CheckConstraint("total_amount > 0", name="ck_fiscal_documents_total_positive"),
        CheckConstraint("document_model IN ('55','65')", name="ck_fiscal_documents_model"),
        CheckConstraint("purpose_code IS NULL OR purpose_code IN ('1','2','3','4')", name="ck_fiscal_documents_purpose_code"),
        CheckConstraint(
            "(purpose_code = '4' AND referenced_access_key IS NOT NULL) OR "
            "(purpose_code IS DISTINCT FROM '4' AND referenced_access_key IS NULL)",
            name="ck_fiscal_documents_return_reference",
        ),
        CheckConstraint("authorization_status IS NULL OR authorization_status IN ('100','150')", name="ck_fiscal_documents_authorization_status"),
        CheckConstraint(
            "status IN ('pending_review','confirmed','rejected')",
            name="ck_fiscal_documents_status",
        ),
        CheckConstraint(
            "(status = 'confirmed' AND transaction_id IS NOT NULL) OR "
            "(status <> 'confirmed' AND transaction_id IS NULL)",
            name="ck_fiscal_documents_confirmation_state",
        ),
        CheckConstraint(
            "transaction_type IS NULL OR transaction_type IN ('income','expense')",
            name="ck_fiscal_documents_transaction_type",
        ),
        Index("ix_fiscal_documents_user_status_created", "user_id", "status", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    access_key: Mapped[str] = mapped_column(String(44), nullable=False)
    document_model: Mapped[str] = mapped_column(String(2), nullable=False)
    authorization_status: Mapped[str | None] = mapped_column(String(3))
    purpose_code: Mapped[str | None] = mapped_column(String(1))
    referenced_access_key: Mapped[str | None] = mapped_column(String(44))
    xml_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    file_name: Mapped[str] = mapped_column(String(180), nullable=False)
    raw_xml: Mapped[str] = mapped_column(Text, nullable=False)
    issuer_name: Mapped[str] = mapped_column(String(180), nullable=False)
    issuer_tax_id: Mapped[str | None] = mapped_column(String(14))
    recipient_name: Mapped[str | None] = mapped_column(String(180))
    recipient_tax_id: Mapped[str | None] = mapped_column(String(14))
    document_number: Mapped[str] = mapped_column(String(12), nullable=False)
    series: Mapped[str | None] = mapped_column(String(4))
    issue_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="BRL", server_default="BRL", nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), default="pending_review", server_default="pending_review", nullable=False
    )
    transaction_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    transaction_type: Mapped[str | None] = mapped_column(String(10))
    review_note: Mapped[str | None] = mapped_column(String(500))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class FiscalDocumentItem(Base):
    __tablename__ = "fiscal_document_items"
    __table_args__ = (
        ForeignKeyConstraint(
            ["document_id", "user_id"],
            ["fiscal_documents.id", "fiscal_documents.user_id"],
            name="fk_fiscal_document_items_document_owner",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("id", "user_id", name="uq_fiscal_document_items_id_user"),
        UniqueConstraint("document_id", "line_number", name="uq_fiscal_document_items_line"),
        CheckConstraint("line_number > 0", name="ck_fiscal_document_items_line_positive"),
        CheckConstraint("quantity > 0", name="ck_fiscal_document_items_quantity_positive"),
        CheckConstraint("unit_price >= 0", name="ck_fiscal_document_items_unit_price_nonnegative"),
        CheckConstraint("total_amount >= 0", name="ck_fiscal_document_items_total_nonnegative"),
        Index("ix_fiscal_document_items_user_document", "user_id", "document_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    document_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    line_number: Mapped[int] = mapped_column(nullable=False)
    product_code: Mapped[str | None] = mapped_column(String(60))
    description: Mapped[str] = mapped_column(String(240), nullable=False)
    ncm: Mapped[str | None] = mapped_column(String(8))
    cfop: Mapped[str | None] = mapped_column(String(4))
    unit: Mapped[str | None] = mapped_column(String(8))
    quantity: Mapped[Decimal] = mapped_column(Numeric(28, 4), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(28, 10), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
