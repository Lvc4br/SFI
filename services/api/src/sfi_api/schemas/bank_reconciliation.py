import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class StatementImportResponse(BaseModel):
    import_id: uuid.UUID
    rows_processed: int
    created: int
    skipped: int


class StatementImportItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    account_id: uuid.UUID
    file_name: str
    row_count: int
    created_at: datetime


class StatementEntryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    import_id: uuid.UUID
    account_id: uuid.UUID
    external_id: str | None
    occurred_at: datetime
    description: str
    transaction_type: str
    amount: Decimal
    status: str
    matched_transaction_id: uuid.UUID | None
    matched_at: datetime | None
    created_at: datetime


class MatchStatementEntry(BaseModel):
    transaction_id: uuid.UUID


class ReconciliationSummary(BaseModel):
    account_id: uuid.UUID
    total_entries: int
    matched: int
    unmatched: int
    ignored: int
    unmatched_income: Decimal
    unmatched_expense: Decimal


class MatchCandidate(BaseModel):
    id: uuid.UUID
    description: str
    occurred_at: datetime
    transaction_type: Literal["income", "expense"]
    amount: Decimal
