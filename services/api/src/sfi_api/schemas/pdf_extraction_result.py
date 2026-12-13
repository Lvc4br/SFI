import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class PdfExtractionReviewRequest(BaseModel):
    decision: Literal["accepted", "rejected"]


class PdfExtractionResultResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    job_id: uuid.UUID
    extracted_text: str
    char_count: int
    page_count: int
    content_sha256: str
    parser_version: str
    status: Literal["pending_review", "accepted", "rejected"]
    created_at: datetime
    reviewed_at: datetime | None
