import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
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


class CatalogProduct(Base):
    __tablename__ = "catalog_products"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_catalog_products_id_user"),
        UniqueConstraint("user_id", "barcode", name="uq_catalog_products_user_barcode"),
        CheckConstraint("length(trim(name)) > 0", name="ck_catalog_products_name_nonempty"),
        Index("ix_catalog_products_user_active_name", "user_id", "is_active", "name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    brand: Mapped[str | None] = mapped_column(String(100))
    category: Mapped[str | None] = mapped_column(String(80))
    barcode: Mapped[str | None] = mapped_column(String(14))
    notes: Mapped[str | None] = mapped_column(String(500))
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class CatalogProductVariant(Base):
    __tablename__ = "catalog_product_variants"
    __table_args__ = (
        ForeignKeyConstraint(
            ["product_id", "user_id"],
            ["catalog_products.id", "catalog_products.user_id"],
            name="fk_catalog_variants_product_owner",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("id", "user_id", name="uq_catalog_variants_id_user"),
        UniqueConstraint("id", "product_id", "user_id", name="uq_catalog_variants_product_owner"),
        UniqueConstraint("user_id", "barcode", name="uq_catalog_variants_user_barcode"),
        UniqueConstraint("product_id", "variant_name", name="uq_catalog_variants_product_name"),
        CheckConstraint("package_quantity > 0", name="ck_catalog_variants_quantity_positive"),
        CheckConstraint(
            "package_unit IN ('un','kg','g','l','ml')",
            name="ck_catalog_variants_package_unit",
        ),
        Index("ix_catalog_variants_user_product", "user_id", "product_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    product_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    variant_name: Mapped[str] = mapped_column(String(120), nullable=False)
    barcode: Mapped[str | None] = mapped_column(String(14))
    package_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    package_unit: Mapped[str] = mapped_column(String(2), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class CatalogPriceObservation(Base):
    __tablename__ = "catalog_price_observations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["variant_id", "product_id", "user_id"],
            [
                "catalog_product_variants.id",
                "catalog_product_variants.product_id",
                "catalog_product_variants.user_id",
            ],
            name="fk_catalog_prices_variant_owner",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["fiscal_document_item_id", "user_id"],
            ["fiscal_document_items.id", "fiscal_document_items.user_id"],
            name="fk_catalog_prices_fiscal_item_owner",
            ondelete="CASCADE",
        ),
        UniqueConstraint("id", "user_id", name="uq_catalog_prices_id_user"),
        UniqueConstraint("user_id", "fiscal_document_item_id", name="uq_catalog_prices_fiscal_item_user"),
        CheckConstraint(
            "(source_type = 'manual' AND fiscal_document_item_id IS NULL "
            "AND source_quantity IS NULL AND source_unit IS NULL) OR "
            "(source_type = 'fiscal' AND fiscal_document_item_id IS NOT NULL "
            "AND source_quantity IS NOT NULL AND source_unit IS NOT NULL)",
            name="ck_catalog_prices_source_reference",
        ),
        CheckConstraint("source_type IN ('manual','fiscal')", name="ck_catalog_prices_source_type"),
        CheckConstraint("purchase_quantity > 0", name="ck_catalog_prices_purchase_quantity_positive"),
        CheckConstraint("total_price > 0", name="ck_catalog_prices_total_positive"),
        CheckConstraint("normalized_quantity > 0", name="ck_catalog_prices_normalized_quantity_positive"),
        CheckConstraint("normalized_unit IN ('un','g','ml')", name="ck_catalog_prices_normalized_unit"),
        CheckConstraint("normalized_unit_price > 0", name="ck_catalog_prices_unit_price_positive"),
        Index(
            "ix_catalog_prices_user_variant_observed",
            "user_id",
            "variant_id",
            "observed_at",
        ),
        Index(
            "ix_catalog_prices_user_product_observed",
            "user_id",
            "product_id",
            "observed_at",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    product_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    variant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    purchase_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    total_price: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    normalized_quantity: Mapped[Decimal] = mapped_column(Numeric(38, 6), nullable=False)
    normalized_unit: Mapped[str] = mapped_column(String(2), nullable=False)
    normalized_unit_price: Mapped[Decimal] = mapped_column(Numeric(38, 12), nullable=False)
    source_type: Mapped[str] = mapped_column(
        String(12), default="manual", server_default="manual", nullable=False
    )
    fiscal_document_item_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    source_quantity: Mapped[Decimal | None] = mapped_column(Numeric(28, 4))
    source_unit: Mapped[str | None] = mapped_column(String(8))
    note: Mapped[str | None] = mapped_column(String(240))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
