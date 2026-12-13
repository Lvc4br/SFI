import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field


CandidateId = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class PdfStatementCandidate(BaseModel):
    candidate_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    line_number: int = Field(ge=1, le=10_000)
    occurred_at: datetime
    description: str = Field(min_length=1, max_length=180)
    transaction_type: Literal["income", "expense"]
    amount: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    raw_line: str = Field(max_length=1000)


class PdfExtractionImportRequest(BaseModel):
    account_id: uuid.UUID
    candidate_ids: list[CandidateId] = Field(min_length=1, max_length=5000)
