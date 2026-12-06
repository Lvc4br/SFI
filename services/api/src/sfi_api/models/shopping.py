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


class ShoppingList(Base):
    __tablename__ = "shopping_lists"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_shopping_lists_id_user"),
        CheckConstraint(
            "budget_limit IS NULL OR budget_limit >= 0",
            name="ck_shopping_lists_budget_nonnegative",
        ),
        Index("ix_shopping_lists_user_created", "user_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    budget_limit: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ShoppingListItem(Base):
    __tablename__ = "shopping_list_items"
    __table_args__ = (
        ForeignKeyConstraint(
            ["shopping_list_id", "user_id"],
            ["shopping_lists.id", "shopping_lists.user_id"],
            name="fk_shopping_items_list_owner",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["category_id", "user_id"],
            ["categories.id", "categories.user_id"],
            name="fk_shopping_items_category_owner",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["expense_transaction_id", "user_id"],
            ["transactions.id", "transactions.user_id"],
            name="fk_shopping_items_expense_owner",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["catalog_product_id", "user_id"],
            ["catalog_products.id", "catalog_products.user_id"],
            name="fk_shopping_items_catalog_product_owner",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["catalog_variant_id", "catalog_product_id", "user_id"],
            [
                "catalog_product_variants.id",
                "catalog_product_variants.product_id",
                "catalog_product_variants.user_id",
            ],
            name="fk_shopping_items_catalog_variant_owner",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("id", "user_id", name="uq_shopping_items_id_user"),
        UniqueConstraint("expense_transaction_id", name="uq_shopping_items_expense_transaction"),
        CheckConstraint("quantity > 0", name="ck_shopping_items_quantity_positive"),
        CheckConstraint(
            "(catalog_product_id IS NULL AND catalog_variant_id IS NULL) OR "
            "(catalog_product_id IS NOT NULL AND catalog_variant_id IS NOT NULL)",
            name="ck_shopping_items_catalog_mapping_pair",
        ),
        CheckConstraint(
            "estimated_unit_price IS NULL OR estimated_unit_price >= 0",
            name="ck_shopping_items_estimate_nonnegative",
        ),
        CheckConstraint(
            "actual_total IS NULL OR actual_total >= 0",
            name="ck_shopping_items_actual_nonnegative",
        ),
        CheckConstraint(
            "target_unit_price IS NULL OR target_unit_price >= 0",
            name="ck_shopping_items_target_price_nonnegative",
        ),
        Index("ix_shopping_items_list_created", "shopping_list_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    shopping_list_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    category_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    catalog_product_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    catalog_variant_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), default=Decimal("1"), nullable=False)
    estimated_unit_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    target_unit_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    actual_total: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    is_completed: Mapped[bool] = mapped_column(default=False, nullable=False)
    expense_transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
