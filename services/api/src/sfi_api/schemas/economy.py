from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class EconomicIndicatorObservationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    observation_date: date
    value: Decimal
    source_name: str
    source_series_code: str
    source_url: str
    retrieved_at: datetime


class EconomicIndicatorResponse(BaseModel):
    code: str
    name: str
    description: str
    unit: str
    frequency: str
    source_name: str
    source_series_code: str
    source_url: str
    latest: EconomicIndicatorObservationResponse | None


class EconomicIndicatorRefreshResponse(BaseModel):
    code: str
    refreshed: bool
    updated_observations: int
    message: str
    latest: EconomicIndicatorObservationResponse | None
