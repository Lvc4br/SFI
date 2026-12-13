import uuid

from pydantic import BaseModel, ConfigDict


class PdfExtractionJobSubmissionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    task_type: str
    status: str
