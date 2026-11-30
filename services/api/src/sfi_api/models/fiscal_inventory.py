# ruff: noqa: E501
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Numeric,
    SmallInteger,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from sfi_api.models.base import Base


class InventoryProduct(Base):
    __tablename__ = "inventory_products"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_inventory_products_id_user"),
        UniqueConstraint("user_id", "barcode", name="uq_inventory_products_user_barcode"),
        CheckConstraint("on_hand_quantity >= 0", name="ck_inventory_products_quantity_nonnegative"),
        CheckConstraint("average_unit_cost >= 0", name="ck_inventory_products_cost_nonnegative"),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(160), nullable=False)
    barcode: Mapped[str | None] = mapped_column(String(32))
    unit: Mapped[str] = mapped_column(String(12), nullable=False)
    on_hand_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=Decimal("0"), nullable=False)
    average_unit_cost: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=Decimal("0"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class FiscalDocument(Base):
    __tablename__ = "fiscal_documents"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_fiscal_documents_id_user"),
        UniqueConstraint("user_id", "access_key", name="uq_fiscal_documents_access_key"),
        UniqueConstraint("transaction_id", "user_id", name="uq_fiscal_documents_transaction"),
        ForeignKeyConstraint(["transaction_id", "user_id"], ["transactions.id", "transactions.user_id"], name="fk_fiscal_documents_transaction_owner", ondelete="RESTRICT"),
        CheckConstraint("total_amount >= 0", name="ck_fiscal_documents_total_nonnegative"),
        CheckConstraint("status IN ('imported','reviewed')", name="ck_fiscal_documents_status"),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    transaction_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    access_key: Mapped[str] = mapped_column(String(44), nullable=False)
    document_number: Mapped[str] = mapped_column(String(20), nullable=False)
    series: Mapped[str] = mapped_column(String(10), nullable=False)
    issuer_name: Mapped[str] = mapped_column(String(160), nullable=False)
    issuer_tax_id: Mapped[str | None] = mapped_column(String(20))
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="BRL", nullable=False)
    xml_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(12), default="imported", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class FiscalDocumentItem(Base):
    __tablename__ = "fiscal_document_items"
    __table_args__ = (
        ForeignKeyConstraint(["document_id", "user_id"], ["fiscal_documents.id", "fiscal_documents.user_id"], name="fk_fiscal_document_items_document_owner", ondelete="RESTRICT"),
        ForeignKeyConstraint(["product_id", "user_id"], ["inventory_products.id", "inventory_products.user_id"], name="fk_fiscal_document_items_product_owner", ondelete="RESTRICT"),
        UniqueConstraint("id", "user_id", name="uq_fiscal_document_items_id_user"),
        UniqueConstraint("user_id", "document_id", "item_number", name="uq_fiscal_document_item_number"),
        CheckConstraint("item_number > 0", name="ck_fiscal_document_item_number"),
        CheckConstraint("quantity > 0", name="ck_fiscal_document_item_quantity_positive"),
        CheckConstraint("unit_price >= 0 AND total_price >= 0", name="ck_fiscal_document_item_prices_nonnegative"),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    document_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    item_number: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    supplier_code: Mapped[str | None] = mapped_column(String(60))
    barcode: Mapped[str | None] = mapped_column(String(32))
    description: Mapped[str] = mapped_column(String(160), nullable=False)
    ncm: Mapped[str | None] = mapped_column(String(12))
    cfop: Mapped[str | None] = mapped_column(String(8))
    unit: Mapped[str] = mapped_column(String(12), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    total_price: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class InventoryMovement(Base):
    __tablename__ = "inventory_movements"
    __table_args__ = (
        ForeignKeyConstraint(["product_id", "user_id"], ["inventory_products.id", "inventory_products.user_id"], name="fk_inventory_movements_product_owner", ondelete="RESTRICT"),
        ForeignKeyConstraint(["document_item_id", "user_id"], ["fiscal_document_items.id", "fiscal_document_items.user_id"], name="fk_inventory_movements_document_item_owner", ondelete="RESTRICT"),
        UniqueConstraint("user_id", "idempotency_key", name="uq_inventory_movement_idempotency"),
        UniqueConstraint("document_item_id", "user_id", name="uq_inventory_movement_document_item"),
        CheckConstraint("movement_type IN ('purchase','consumption','adjustment')", name="ck_inventory_movement_type"),
        CheckConstraint("quantity > 0", name="ck_inventory_movement_quantity_positive"),
        CheckConstraint("unit_cost >= 0", name="ck_inventory_movement_cost_nonnegative"),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    document_item_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    movement_type: Mapped[str] = mapped_column(String(16), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
