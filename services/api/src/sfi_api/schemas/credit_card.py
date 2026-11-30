import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class CreditCardCreate(BaseModel):
    account_id: uuid.UUID
    name: str = Field(min_length=1, max_length=80)
    credit_limit: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    closing_day: int = Field(ge=1, le=31)
    due_day: int = Field(ge=1, le=31)
    timezone: str = Field(default="America/Sao_Paulo", min_length=1, max_length=64)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Informe um nome para o cartão.")
        return value

    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("Fuso horário IANA inválido.") from exc
        return value


class CreditCardResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    account_id: uuid.UUID
    name: str
    credit_limit: Decimal
    currency: str
    closing_day: int
    due_day: int
    timezone: str
    created_at: datetime


class CreditCardInvoiceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    credit_card_id: uuid.UUID
    period: str
    closing_at: datetime
    due_at: datetime
    status: str
    created_at: datetime


class CreditCardPurchaseCreate(BaseModel):
    category_id: uuid.UUID | None = None
    description: str = Field(min_length=1, max_length=160)
    total_amount: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    installment_count: int = Field(default=1, ge=1, le=60)
    occurred_at: datetime
    idempotency_key: str = Field(min_length=16, max_length=100)

    @field_validator("occurred_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("A data da compra precisa conter fuso horário.")
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def require_positive_installments(self) -> Self:
        cents = int(self.total_amount * 100)
        if cents < self.installment_count:
            raise ValueError("O valor precisa permitir ao menos R$ 0,01 em cada parcela.")
        return self

    @field_validator("description")
    @classmethod
    def clean_description(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Informe a descrição da compra.")
        return value



class CreditCardInstallmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    invoice_id: uuid.UUID
    installment_number: int
    amount: Decimal


class CreditCardPurchaseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    credit_card_id: uuid.UUID
    description: str
    total_amount: Decimal
    installment_count: int
    occurred_at: datetime
    installments: list[CreditCardInstallmentResponse]



class CreditCardInvoicePaymentCreate(BaseModel):
    source_account_id: uuid.UUID
    amount: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    paid_at: datetime
    idempotency_key: str = Field(min_length=16, max_length=100)

    @field_validator("paid_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("A data do pagamento precisa conter fuso horário.")
        return value.astimezone(UTC)


class CreditCardInvoicePaymentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    invoice_id: uuid.UUID
    source_account_id: uuid.UUID
    transfer_id: uuid.UUID
    amount: Decimal
    paid_at: datetime
    reversed_at: datetime | None = None
    reversal_transfer_id: uuid.UUID | None = None


class CreditCardInvoicePaymentReversalCreate(BaseModel):
    idempotency_key: str = Field(min_length=16, max_length=100)


class CreditCardInvoicePaymentReversalResponse(BaseModel):
    payment: CreditCardInvoicePaymentResponse
    reversal_transfer_id: uuid.UUID
    reversed_at: datetime
