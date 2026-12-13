import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class PdfExtractionResultRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    job_id: uuid.UUID
    parser_schema_version: int
    parser_output: dict[str, Any]
    review_status: Literal["pending", "accepted", "rejected"]
    created_at: datetime
    retention_until: datetime
    reviewed_at: datetime | None
