import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class FiscalDocumentItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    line_number: int
    product_code: str | None
    description: str
    ncm: str | None
    cfop: str | None
    unit: str | None
    quantity: Decimal
    unit_price: Decimal
    total_amount: Decimal
    stock_imported: bool = False
    stock_consumed: bool = False
    price_recorded: bool = False


class FiscalDocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    access_key: str
    document_model: str
    authorization_status: str | None
    purpose_code: str | None
    referenced_access_key: str | None
    file_name: str
    issuer_name: str
    issuer_tax_id: str | None
    recipient_name: str | None
    recipient_tax_id: str | None
    document_number: str
    series: str | None
    issue_at: datetime
    total_amount: Decimal
    currency: str
    status: str
    transaction_id: uuid.UUID | None
    transaction_type: str | None
    review_note: str | None
    confirmed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class FiscalDocumentDetail(FiscalDocumentResponse):
    items: list[FiscalDocumentItemResponse]


class FiscalDocumentConfirm(BaseModel):
    account_id: uuid.UUID
    transaction_type: Literal["income", "expense"]
    category_id: uuid.UUID | None = None
    description: str | None = Field(default=None, min_length=1, max_length=160)

    @field_validator("description")
    @classmethod
    def clean_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Informe uma descrição válida.")
        return value


class FiscalDocumentReject(BaseModel):
    reason: str = Field(min_length=1, max_length=500)

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Informe o motivo da rejeição.")
        return value


class FiscalCatalogPriceMap(BaseModel):
    product_id: uuid.UUID
    variant_id: uuid.UUID
