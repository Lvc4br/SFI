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
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from sfi_api.models.base import Base


class FiscalReturnReview(Base):
    __tablename__ = "fiscal_return_reviews"
    __table_args__ = (
        ForeignKeyConstraint(
            ["return_document_item_id", "user_id"],
            ["fiscal_document_items.id", "fiscal_document_items.user_id"],
            name="fk_fiscal_return_reviews_return_item_owner",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["original_document_item_id", "user_id"],
            ["fiscal_document_items.id", "fiscal_document_items.user_id"],
            name="fk_fiscal_return_reviews_original_item_owner",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["original_operation_id", "product_id", "user_id"],
            ["pantry_operations.id", "pantry_operations.product_id", "pantry_operations.user_id"],
            name="fk_fiscal_return_reviews_operation_owner",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["product_id", "user_id"],
            ["pantry_products.id", "pantry_products.user_id"],
            name="fk_fiscal_return_reviews_product_owner",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["target_lot_id", "product_id", "user_id"],
            ["pantry_lots.id", "pantry_lots.product_id", "pantry_lots.user_id"],
            name="fk_fiscal_return_reviews_target_lot_owner",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("id", "user_id", name="uq_fiscal_return_reviews_id_user"),
        UniqueConstraint(
            "user_id", "return_document_item_id",
            name="uq_fiscal_return_reviews_return_item_user",
        ),
        UniqueConstraint(
            "user_id", "idempotency_key",
            name="uq_fiscal_return_reviews_user_key",
        ),
        CheckConstraint("quantity > 0", name="ck_fiscal_return_reviews_quantity_positive"),
        CheckConstraint(
            "input_quantity > 0",
            name="ck_fiscal_return_reviews_input_quantity_positive",
        ),
        CheckConstraint(
            "input_unit IN ('un','kg','g','l','ml')",
            name="ck_fiscal_return_reviews_input_unit",
        ),
        CheckConstraint(
            "decision IN ('quarantined','restocked','discarded')",
            name="ck_fiscal_return_reviews_decision",
        ),
        CheckConstraint(
            "(decision = 'restocked' AND target_lot_id IS NOT NULL) OR "
            "(decision <> 'restocked' AND target_lot_id IS NULL)",
            name="ck_fiscal_return_reviews_target_lot",
        ),
        CheckConstraint(
            "(decision = 'quarantined' AND resolved_at IS NULL) OR "
            "(decision <> 'quarantined' AND resolved_at IS NOT NULL)",
            name="ck_fiscal_return_reviews_resolution_state",
        ),
        Index(
            "ix_fiscal_return_reviews_user_original_operation",
            "user_id", "original_operation_id",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    return_document_item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    original_document_item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    original_operation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    product_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    target_lot_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    decision: Mapped[str] = mapped_column(String(12), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    input_quantity: Mapped[Decimal] = mapped_column(Numeric(28, 4), nullable=False)
    input_unit: Mapped[str] = mapped_column(String(2), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    resolution_hash: Mapped[str | None] = mapped_column(String(64))
    review_note: Mapped[str | None] = mapped_column(String(240))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
