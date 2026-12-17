import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CreditCardCreate(BaseModel):
    account_id: uuid.UUID
    name: str = Field(min_length=1, max_length=80)
    credit_limit: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    closing_day: int = Field(ge=1, le=31)
    due_day: int = Field(ge=1, le=31)
    timezone: str = Field(default="America/Sao_Paulo", min_length=1, max_length=64)

    @field_validator("name")
    @classmethod
    def trim_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Informe o nome do cartão.")
        return value

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("Informe um fuso horário IANA válido.") from None
        return value


class CreditCardResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    account_id: uuid.UUID
    name: str
    credit_limit: Decimal
    closing_day: int
    due_day: int
    timezone: str
    created_at: datetime


class CreditCardPurchaseCreate(BaseModel):
    category_id: uuid.UUID | None = None
    description: str = Field(min_length=1, max_length=160)
    amount: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    installments_count: int = Field(default=1, ge=1, le=48)
    purchased_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    idempotency_key: str = Field(min_length=16, max_length=100)

    @field_validator("description")
    @classmethod
    def trim_description(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Informe a descrição da compra.")
        return value

    @field_validator("purchased_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("A data da compra precisa conter fuso horário.")
        return value.astimezone(UTC)


class CreditCardPurchaseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    credit_card_id: uuid.UUID
    category_id: uuid.UUID | None
    description: str
    amount: Decimal
    installments_count: int
    currency: str
    purchased_at: datetime
    created_at: datetime


class CreditCardInstallmentResponse(BaseModel):
    id: uuid.UUID
    purchase_id: uuid.UUID
    invoice_id: uuid.UUID
    installment_number: int
    amount: Decimal


class CreditCardInvoiceResponse(BaseModel):
    id: uuid.UUID
    credit_card_id: uuid.UUID
    period_start: datetime
    period_end: datetime
    due_date: datetime
    closed_at: datetime | None
    total_amount: Decimal
    paid_amount: Decimal
    outstanding_amount: Decimal
    credit_amount: Decimal = Decimal("0.00")
    status: Literal["open", "closed", "partially_paid", "paid", "credited", "overdue"]


class CreditCardPurchaseReversalCreate(BaseModel):
    reason: str | None = Field(default=None, max_length=500)
    reversed_at: datetime | None = None

    @field_validator("reason")
    @classmethod
    def trim_reason(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("reversed_at")
    @classmethod
    def require_timezone(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("A data do estorno precisa conter fuso horário.")
        return value.astimezone(UTC)


class CreditCardPurchaseReversalAllocationResponse(BaseModel):
    installment_id: uuid.UUID
    invoice_id: uuid.UUID
    installment_number: int
    amount: Decimal


class CreditCardPurchaseReversalResponse(BaseModel):
    id: uuid.UUID
    purchase_id: uuid.UUID
    amount: Decimal
    currency: str
    reason: str | None
    reversed_at: datetime
    allocations: list[CreditCardPurchaseReversalAllocationResponse]


class CreditCardInvoicePaymentCreate(BaseModel):
    source_account_id: uuid.UUID
    amount: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    paid_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    idempotency_key: str = Field(min_length=16, max_length=100)

    @field_validator("paid_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("A data do pagamento precisa conter fuso horário.")
        return value.astimezone(UTC)


class CreditCardInvoicePaymentResponse(BaseModel):
    invoice_id: uuid.UUID
    transfer_id: uuid.UUID
    amount: Decimal
    paid_at: datetime
    outstanding_amount: Decimal
    status: Literal["open", "closed", "partially_paid", "paid", "credited", "overdue"]
