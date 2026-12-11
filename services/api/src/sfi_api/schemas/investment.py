# ruff: noqa: E501
from datetime import UTC, date, datetime  # noqa: I001
from decimal import ROUND_HALF_UP, Decimal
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
    tracking_start_date: date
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
    patrimony_item_id: UUID
    name: str
    symbol: str | None
    asset_type: str
    market: str | None
    currency: str
    quantity: Decimal
    tracking_start_date: date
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
    id: UUID
    position_id: UUID
    unit_price: Decimal
    price_date: date
    source: str
    source_url: str | None
    recorded_at: datetime


class InvestmentQuoteObservationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    position_id: UUID
    provider: str
    provider_instrument_id: str
    symbol: str
    market: str
    asset_type: str
    currency: str
    unit_price: Decimal
    market_timestamp: datetime
    collected_at: datetime
    price_kind: str
    adapter_version: str
    source_url: str | None
    quality: str
    recorded_at: datetime


class InvestmentEventCreate(BaseModel):
    event_type: Literal["purchase", "sale", "dividend", "interest"]
    quantity: Decimal | None = Field(default=None, gt=0, max_digits=24, decimal_places=8)
    unit_price: Decimal | None = Field(default=None, ge=0, max_digits=20, decimal_places=8)
    gross_amount: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=2)
    fees: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=18, decimal_places=2)
    taxes: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=18, decimal_places=2)
    occurred_at: datetime
    source: str = Field(min_length=1, max_length=100)
    notes: str | None = Field(default=None, max_length=500)
    transaction_id: UUID | None = None
    idempotency_key: str = Field(min_length=16, max_length=100)

    @field_validator("occurred_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("A data do evento precisa conter fuso horário.")
        return value.astimezone(UTC)

    @field_validator("source")
    @classmethod
    def clean_event_source(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Informe a origem do evento.")
        return value

    @model_validator(mode="after")
    def validate_event_amounts(self):
        if self.event_type in {"purchase", "sale"}:
            if self.quantity is None or self.unit_price is None:
                raise ValueError("Compra e venda exigem quantidade e preço unitário.")
            expected_gross = (self.quantity * self.unit_price).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            if self.gross_amount is not None and self.gross_amount != expected_gross:
                raise ValueError("O valor bruto precisa corresponder à quantidade multiplicada pelo preço.")
            self.gross_amount = expected_gross
        else:
            if self.quantity is not None or self.unit_price is not None:
                raise ValueError("Dividendos e juros não aceitam quantidade ou preço unitário.")
            if self.gross_amount is None or self.gross_amount <= 0:
                raise ValueError("Informe um valor bruto positivo para o rendimento.")

        net = (
            self.gross_amount + self.fees + self.taxes
            if self.event_type == "purchase"
            else self.gross_amount - self.fees - self.taxes
        )
        if net < 0:
            raise ValueError("Taxas e impostos não podem superar o valor bruto.")
        if net > Decimal("9999999999999999.99"):
            raise ValueError("O valor líquido excede o limite financeiro suportado.")
        return self


class InvestmentEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    position_id: UUID
    event_type: str
    quantity: Decimal | None
    unit_price: Decimal | None
    gross_amount: Decimal
    fees: Decimal
    taxes: Decimal
    net_amount: Decimal
    realized_gain: Decimal | None
    transaction_id: UUID | None
    occurred_at: datetime
    source: str
    notes: str | None
    created_at: datetime


class InvestmentPositionPerformanceResponse(BaseModel):
    position_id: UUID
    name: str
    currency: str
    tracking_start_date: date
    quantity_at_end: Decimal
    valuation_date: date | None
    price_age_days: int | None
    nominal_xirr_percent: Decimal | None
    nominal_status: str
    real_xirr_percent: Decimal | None
    real_status: str
    real_valuation_date: date | None
    market_value_terminal: Decimal | None
    market_value_status: str
    cost_basis_remaining: Decimal
    unrealized_gain: Decimal | None
    realized_gain: Decimal
    income_net: Decimal
    event_count: int


class InvestmentCurrencyPerformanceResponse(BaseModel):
    currency: str
    nominal_xirr_percent: Decimal | None
    nominal_status: str
    positions_included: int
    positions_excluded: int
    real_xirr_percent: Decimal | None
    real_status: str
    real_positions_included: int
    real_positions_excluded: int
    real_as_of_date: date | None
    ipca_last_observation_date: date | None
    ipca_source_name: str | None
    ipca_series_code: str | None
    ipca_source_url: str | None


class InvestmentPerformanceResponse(BaseModel):
    as_of_date: date
    real_as_of_date: date | None
    positions: list[InvestmentPositionPerformanceResponse]
    by_currency: list[InvestmentCurrencyPerformanceResponse]
