from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from sfi_api.schemas.investment import AssetType


InstrumentMatchMethod = Literal["symbol_market", "manual_review"]


class InvestmentInstrumentMappingCreate(BaseModel):
    provider: str = Field(min_length=2, max_length=40, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    provider_instrument_id: str = Field(min_length=1, max_length=120)
    symbol: str = Field(min_length=1, max_length=24)
    market: str = Field(min_length=1, max_length=60)
    asset_type: AssetType
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    match_method: InstrumentMatchMethod

    @field_validator("provider_instrument_id", "symbol", "market")
    @classmethod
    def normalize_required_identity(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("O identificador do instrumento não pode ficar vazio.")
        return value.upper()


class InvestmentInstrumentMappingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    position_id: UUID
    provider: str
    provider_instrument_id: str
    symbol: str
    market: str
    asset_type: str
    currency: str
    match_method: str
    status: str
    confirmed_at: datetime | None
    created_at: datetime
    updated_at: datetime
