import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class InvestmentAssetCreate(BaseModel):
    symbol: str = Field(min_length=1, max_length=24)
    name: str = Field(min_length=1, max_length=120)
    asset_type: Literal["stock", "etf", "reit", "bond", "fund", "crypto", "other"]
    currency: str = Field(default="BRL", pattern=r"^[A-Z]{3}$")

    @field_validator("symbol", "name")
    @classmethod
    def clean_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Preencha o símbolo e o nome do ativo.")
        return value


class InvestmentAssetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    symbol: str
    name: str
    asset_type: str
    currency: str
    quantity: Decimal
    average_cost: Decimal
    created_at: datetime
    updated_at: datetime


class InvestmentTransactionCreate(BaseModel):
    account_id: uuid.UUID
    transaction_type: Literal["buy", "sell"]
    quantity: Decimal = Field(gt=0, max_digits=20, decimal_places=8)
    unit_price: Decimal = Field(gt=0, max_digits=20, decimal_places=8)
    fees: Decimal = Field(default=Decimal("0"), ge=0, max_digits=18, decimal_places=2)
    occurred_at: datetime
    idempotency_key: str = Field(min_length=16, max_length=100)

    @field_validator("occurred_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("A data da operação precisa conter fuso horário.")
        return value.astimezone(UTC)


class InvestmentTransactionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    asset_id: uuid.UUID
    account_id: uuid.UUID
    ledger_transaction_id: uuid.UUID
    transaction_type: str
    quantity: Decimal
    unit_price: Decimal
    fees: Decimal
    total_amount: Decimal
    realized_gain: Decimal | None
    currency: str
    occurred_at: datetime


class MarketQuoteCreate(BaseModel):
    price: Decimal = Field(gt=0, max_digits=20, decimal_places=8)
    source: str = Field(min_length=1, max_length=80)
    as_of: datetime

    @field_validator("source")
    @classmethod
    def clean_source(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Informe a origem da cotação.")
        return value

    @field_validator("as_of")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("A data da cotação precisa conter fuso horário.")
        return value.astimezone(UTC)


class MarketQuoteResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    asset_id: uuid.UUID
    price: Decimal
    currency: str
    source: str
    as_of: datetime


class PortfolioAssetSummary(BaseModel):
    asset: InvestmentAssetResponse
    latest_price: Decimal | None
    market_value: Decimal | None
    cost_basis: Decimal
    unrealized_gain: Decimal | None
    quote_as_of: datetime | None


class PortfolioSummaryResponse(BaseModel):
    as_of: datetime
    assets: list[PortfolioAssetSummary]
    total_market_value_by_currency: dict[str, Decimal]


class EconomicIndicatorCreate(BaseModel):
    indicator_code: str = Field(min_length=1, max_length=32)
    indicator_name: str = Field(min_length=1, max_length=100)
    value: Decimal = Field(max_digits=20, decimal_places=8)
    unit: str = Field(min_length=1, max_length=24)
    reference_date: date
    source: str = Field(min_length=1, max_length=80)

    @field_validator("indicator_code", "indicator_name", "unit", "source")
    @classmethod
    def clean_indicator_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Preencha os dados do indicador.")
        return value


class EconomicIndicatorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    indicator_code: str
    indicator_name: str
    value: Decimal
    unit: str
    reference_date: date
    source: str
    created_at: datetime
