import uuid
from datetime import UTC, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ShoppingListCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    budget_limit: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=2)

    @field_validator("name")
    @classmethod
    def trim_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("O nome da lista não pode ficar vazio.")
        return value


class ShoppingListUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    budget_limit: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=2)

    @field_validator("name")
    @classmethod
    def trim_name(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.strip()
        if not value:
            raise ValueError("O nome da lista não pode ficar vazio.")
        return value


class ShoppingItemCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    quantity: Decimal = Field(default=Decimal("1"), gt=0, max_digits=12, decimal_places=3)
    estimated_unit_price: Decimal | None = Field(
        default=None, ge=0, max_digits=18, decimal_places=2
    )
    target_unit_price: Decimal | None = Field(
        default=None, ge=0, max_digits=18, decimal_places=2
    )
    category_id: uuid.UUID | None = None
    catalog_product_id: uuid.UUID | None = None
    catalog_variant_id: uuid.UUID | None = None

    @field_validator("name")
    @classmethod
    def trim_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("O nome do item não pode ficar vazio.")
        return value


class ShoppingItemUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    quantity: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=3)
    estimated_unit_price: Decimal | None = Field(
        default=None, ge=0, max_digits=18, decimal_places=2
    )
    target_unit_price: Decimal | None = Field(
        default=None, ge=0, max_digits=18, decimal_places=2
    )
    category_id: uuid.UUID | None = None
    catalog_product_id: uuid.UUID | None = None
    catalog_variant_id: uuid.UUID | None = None

    @field_validator("name")
    @classmethod
    def trim_name(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.strip()
        if not value:
            raise ValueError("O nome do item não pode ficar vazio.")
        return value


class ShoppingItemComplete(BaseModel):
    account_id: uuid.UUID
    actual_total: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    idempotency_key: str = Field(min_length=16, max_length=100)

    @field_validator("occurred_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("A data da compra precisa conter fuso horário.")
        return value.astimezone(UTC)


class ShoppingItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    shopping_list_id: uuid.UUID
    category_id: uuid.UUID | None
    catalog_product_id: uuid.UUID | None
    catalog_variant_id: uuid.UUID | None
    name: str
    quantity: Decimal
    estimated_unit_price: Decimal | None
    target_unit_price: Decimal | None
    actual_total: Decimal | None
    is_completed: bool
    expense_transaction_id: uuid.UUID | None
    completed_at: datetime | None
    created_at: datetime


class ShoppingListResponse(BaseModel):
    id: uuid.UUID
    name: str
    created_at: datetime
    estimated_total: Decimal
    actual_total: Decimal
    projected_total: Decimal
    budget_limit: Decimal | None
    budget_remaining: Decimal | None
    is_over_budget: bool
    completed_items: int
    items: list[ShoppingItemResponse]
