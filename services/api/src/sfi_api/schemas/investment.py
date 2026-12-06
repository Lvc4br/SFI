# ruff: noqa: E501
from datetime import date, datetime  # noqa: I001
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator


AssetType = Literal["stock", "etf", "reit", "fixed_income", "fund", "crypto", "other"]


class InvestmentPositionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    symbol: str | None = Field(default=None, max_length=24)
    asset_type: AssetType
    market: str | None = Field(default=None, max_length=60)
    currency: str = Field(default="BRL", pattern=r"^[A-Z]{3}$")
    quantity: Decimal = Field(gt=0, max_digits=24, decimal_places=8)
    average_cost_unit: Decimal = Field(ge=0, max_digits=20, decimal_places=8)
    current_price_unit: Decimal = Field(ge=0, max_digits=20, decimal_places=8)
    price_date: date
    price_source: str = Field(min_length=1, max_length=100)
    price_source_url: HttpUrl | None = None
    notes: str | None = Field(default=None, max_length=500)
    patrimony_item_id: UUID | None = None
    idempotency_key: str = Field(min_length=16, max_length=100)

    @model_validator(mode="after")
    def validate_total_values(self):
        maximum = Decimal("9999999999999999.99")
        if self.quantity * self.average_cost_unit > maximum:
            raise ValueError("O custo total da posição excede o limite patrimonial suportado.")
        if self.quantity * self.current_price_unit > maximum:
            raise ValueError("O valor total da posição excede o limite patrimonial suportado.")
        return self

    @field_validator("name", "price_source")
    @classmethod
    def clean_required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Informe os campos obrigatórios.")
        return value

    @field_validator("symbol")
    @classmethod
    def clean_symbol(cls, value: str | None) -> str | None:
        return value.strip().upper() or None if value is not None else None


class InvestmentPriceUpdate(BaseModel):
    unit_price: Decimal = Field(ge=0, max_digits=20, decimal_places=8)
    price_date: date
    source: str = Field(min_length=1, max_length=100)
    source_url: HttpUrl | None = None
    idempotency_key: str = Field(min_length=16, max_length=100)

    @field_validator("source")
    @classmethod
    def clean_source(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Informe a origem do preço.")
        return value


class InvestmentPositionResponse(BaseModel):
    id: UUID
    patrimony_item_id: uuid.UUID
    name: str
    symbol: str | None
    asset_type: str
    market: str | None
    currency: str
    quantity: Decimal
    average_cost_unit: Decimal
    current_price_unit: Decimal
    price_date: date
    price_source: str
    price_source_url: str | None
    notes: str | None
    cost_basis: Decimal
    market_value: Decimal
    unrealized_gain: Decimal
    unrealized_return_percent: Decimal | None
    created_at: datetime
    updated_at: datetime


class InvestmentValuationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    position_id: uuid.UUID
    unit_price: Decimal
    price_date: date
    source: str
    source_url: str | None
    recorded_at: datetime
