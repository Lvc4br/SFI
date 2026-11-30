from datetime import datetime

from pydantic import BaseModel


class AIConsentUpdate(BaseModel):
    data_sharing_consent: bool


class AIConsentResponse(BaseModel):
    data_sharing_consent: bool
    consented_at: datetime | None
    updated_at: datetime | None


class AIInsightResponse(BaseModel):
    insight: str
    model: str
    generated_at: datetime
    period_days: int
