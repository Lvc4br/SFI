import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class DebtCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    creditor: str | None = Field(default=None, max_length=100)
    debt_type: Literal["personal_loan", "student_loan", "vehicle", "mortgage", "tax", "other"]
    original_amount: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    current_balance: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=2)
    currency: str = Field(default="BRL", pattern=r"^[A-Z]{3}$")
    interest_rate_apr: Decimal | None = Field(default=None, ge=0, max_digits=8, decimal_places=4)
    due_day: int | None = Field(default=None, ge=1, le=31)
    start_date: date
    target_end_date: date | None = None

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Informe o nome da dívida.")
        return value

    @model_validator(mode="after")
    def validate_current_balance(self):
        if self.current_balance is not None and self.current_balance > self.original_amount:
            raise ValueError("O saldo atual não pode superar o valor original da dívida.")
        return self


class DebtResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    creditor: str | None
    debt_type: str
    original_amount: Decimal
    current_balance: Decimal
    currency: str
    interest_rate_apr: Decimal | None
    due_day: int | None
    start_date: date
    target_end_date: date | None
    status: str
    created_at: datetime
    updated_at: datetime


class DebtPaymentCreate(BaseModel):
    account_id: uuid.UUID
    amount: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    paid_at: datetime
    idempotency_key: str = Field(min_length=16, max_length=100)

    @field_validator("paid_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("A data do pagamento precisa conter fuso horário.")
        return value.astimezone(UTC)


class DebtPaymentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    debt_id: uuid.UUID
    account_id: uuid.UUID
    transaction_id: uuid.UUID
    amount: Decimal
    paid_at: datetime
    reversed_at: datetime | None


class SavingsGoalCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    target_amount: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    currency: str = Field(default="BRL", pattern=r"^[A-Z]{3}$")
    target_date: date | None = None
    target_account_id: uuid.UUID | None = None

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Informe o nome da meta.")
        return value


class SavingsGoalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    target_amount: Decimal
    current_amount: Decimal
    currency: str
    target_date: date | None
    target_account_id: uuid.UUID | None
    status: str
    created_at: datetime
    updated_at: datetime


class GoalContributionCreate(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    occurred_at: datetime
    idempotency_key: str = Field(min_length=16, max_length=100)

    @field_validator("occurred_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("A data do aporte precisa conter fuso horário.")
        return value.astimezone(UTC)


class GoalContributionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    goal_id: uuid.UUID
    amount: Decimal
    occurred_at: datetime


class PatrimonyItemCreate(BaseModel):
    item_type: Literal["asset", "liability"]
    name: str = Field(min_length=1, max_length=100)
    category: str = Field(min_length=1, max_length=40)
    current_value: Decimal = Field(ge=0, max_digits=18, decimal_places=2)
    currency: str = Field(default="BRL", pattern=r"^[A-Z]{3}$")
    valuation_date: date
    notes: str | None = Field(default=None, max_length=500)

    @field_validator("name", "category")
    @classmethod
    def clean_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Preencha os campos obrigatórios.")
        return value


class PatrimonyItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    item_type: str
    name: str
    category: str
    current_value: Decimal
    currency: str
    valuation_date: date
    notes: str | None
    created_at: datetime
    updated_at: datetime


class NetWorthCurrencyTotal(BaseModel):
    currency: str
    assets: Decimal
    liabilities: Decimal
    debts: Decimal
    net_worth: Decimal


class NetWorthResponse(BaseModel):
    as_of: date
    totals_by_currency: list[NetWorthCurrencyTotal]
    items: list[PatrimonyItemResponse]
    debts: list[DebtResponse]
