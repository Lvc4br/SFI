import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class WorkerJobStatus(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    task_type: str
    status: Literal["queued", "processing", "succeeded", "failed", "cancelled"]
    attempts: int
    max_attempts: int
    last_error_code: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
