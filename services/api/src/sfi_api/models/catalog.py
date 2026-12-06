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
