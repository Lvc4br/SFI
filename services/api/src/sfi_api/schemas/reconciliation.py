import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class ReconciliationItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    transaction_id: uuid.UUID | None
    suggested_transaction_id: uuid.UUID | None
    external_reference: str | None
    description: str
    amount: Decimal
    transaction_type: str
    occurred_at: datetime
    status: str
    matched_at: datetime | None


class ReconciliationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    account_id: uuid.UUID
    period_start: date
    period_end: date
    opening_balance: Decimal
    closing_balance: Decimal
    currency: str
    status: str
    created_at: datetime
    completed_at: datetime | None
    items: list[ReconciliationItemResponse] = Field(default_factory=list)


class ReconciliationMatchCreate(BaseModel):
    transaction_id: uuid.UUID


class ReconciliationSummaryResponse(BaseModel):
    reconciliation_id: uuid.UUID
    statement_items: int
    matched_items: int
    unmatched_items: int
    unmatched_book_transactions: int
    statement_difference: Decimal



class ReconciliationCandidateResponse(BaseModel):
    id: uuid.UUID
    description: str
    amount: Decimal
    transaction_type: str
    occurred_at: datetime
