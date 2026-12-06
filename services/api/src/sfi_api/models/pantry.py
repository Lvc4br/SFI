import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from sfi_api.models.base import Base


class PantryProduct(Base):
    __tablename__ = "pantry_products"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_pantry_products_id_user"),
        CheckConstraint("minimum_quantity >= 0", name="ck_pantry_products_minimum_nonnegative"),
        CheckConstraint("base_unit IN ('un','kg','g','l','ml')", name="ck_pantry_products_unit"),
        Index("ix_pantry_products_user_active_name", "user_id", "is_active", "name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    base_unit: Mapped[str] = mapped_column(String(2), nullable=False)
    minimum_quantity: Mapped[Decimal] = mapped_column(
        Numeric(14, 3), default=Decimal("0"), server_default="0", nullable=False
    )
    location: Mapped[str | None] = mapped_column(String(80))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class PantryLot(Base):
    __tablename__ = "pantry_lots"
    __table_args__ = (
        ForeignKeyConstraint(
            ["product_id", "user_id"],
            ["pantry_products.id", "pantry_products.user_id"],
            name="fk_pantry_lots_product_owner",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("id", "user_id", name="uq_pantry_lots_id_user"),
        UniqueConstraint("id", "product_id", "user_id", name="uq_pantry_lots_id_product_user"),
        CheckConstraint("quantity_remaining >= 0", name="ck_pantry_lots_quantity_nonnegative"),
        CheckConstraint("unit_cost IS NULL OR unit_cost >= 0", name="ck_pantry_lots_cost_nonnegative"),
        Index("ix_pantry_lots_user_product_expiry", "user_id", "product_id", "expires_on"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    product_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    lot_code: Mapped[str | None] = mapped_column(String(60))
    expires_on: Mapped[date | None] = mapped_column(Date)
    quantity_remaining: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class PantryOperation(Base):
    __tablename__ = "pantry_operations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["product_id", "user_id"],
            ["pantry_products.id", "pantry_products.user_id"],
            name="fk_pantry_operations_product_owner",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("id", "user_id", name="uq_pantry_operations_id_user"),
        UniqueConstraint("id", "product_id", "user_id", name="uq_pantry_operations_id_product_user"),
        UniqueConstraint("user_id", "fiscal_document_item_id", name="uq_pantry_operations_fiscal_item_user"),
        ForeignKeyConstraint(
            ["fiscal_document_item_id", "user_id"],
            ["fiscal_document_items.id", "fiscal_document_items.user_id"],
            name="fk_pantry_operations_fiscal_item_owner",
            ondelete="RESTRICT",
        ),
        CheckConstraint("quantity > 0", name="ck_pantry_operations_quantity_positive"),
        CheckConstraint(
            "input_quantity IS NULL OR input_quantity > 0",
            name="ck_pantry_operations_input_quantity_positive",
        ),
        CheckConstraint(
            "input_unit IS NULL OR input_unit IN ('un','kg','g','l','ml')",
            name="ck_pantry_operations_input_unit",
        ),
        UniqueConstraint("user_id", "idempotency_key", name="uq_pantry_operations_user_key"),
        CheckConstraint("operation_type IN ('in','out','discard','adjustment')", name="ck_pantry_operations_type"),
        Index("ix_pantry_operations_user_created", "user_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    product_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    operation_type: Mapped[str] = mapped_column(String(12), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    input_quantity: Mapped[Decimal | None] = mapped_column(Numeric(14, 3))
    input_unit: Mapped[str | None] = mapped_column(String(2))
    fiscal_document_item_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    note: Mapped[str | None] = mapped_column(String(240))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class PantryMovement(Base):
    __tablename__ = "pantry_movements"
    __table_args__ = (
        ForeignKeyConstraint(
            ["operation_id", "product_id", "user_id"],
            ["pantry_operations.id", "pantry_operations.product_id", "pantry_operations.user_id"],
            name="fk_pantry_movements_operation_owner",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["product_id", "user_id"],
            ["pantry_products.id", "pantry_products.user_id"],
            name="fk_pantry_movements_product_owner",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["lot_id", "product_id", "user_id"],
            ["pantry_lots.id", "pantry_lots.product_id", "pantry_lots.user_id"],
            name="fk_pantry_movements_lot_owner",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("id", "user_id", name="uq_pantry_movements_id_user"),
        CheckConstraint("quantity_delta <> 0", name="ck_pantry_movements_nonzero"),
        Index("ix_pantry_movements_user_product_created", "user_id", "product_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    operation_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    lot_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    quantity_delta: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )



class PantryNotificationPreference(Base):
    __tablename__ = "pantry_notification_preferences"
    __table_args__ = (
        CheckConstraint(
            "expiry_window_days BETWEEN 1 AND 365",
            name="ck_pantry_notification_expiry_window",
        ),
        CheckConstraint(
            "consumption_window_days BETWEEN 7 AND 180",
            name="ck_pantry_notification_consumption_window",
        ),
        CheckConstraint(
            "lead_time_days BETWEEN 1 AND 90",
            name="ck_pantry_notification_lead_time",
        ),
        CheckConstraint(
            "target_stock_days BETWEEN 1 AND 180",
            name="ck_pantry_notification_target_days",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    low_stock_enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true", nullable=False
    )
    expiry_enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true", nullable=False
    )
    restock_enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true", nullable=False
    )
    expiry_window_days: Mapped[int] = mapped_column(
        Integer, default=30, server_default="30", nullable=False
    )
    consumption_window_days: Mapped[int] = mapped_column(
        Integer, default=30, server_default="30", nullable=False
    )
    lead_time_days: Mapped[int] = mapped_column(
        Integer, default=7, server_default="7", nullable=False
    )
    target_stock_days: Mapped[int] = mapped_column(
        Integer, default=30, server_default="30", nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
