import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class FiscalDocumentItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    product_id: uuid.UUID
    item_number: int
    supplier_code: str | None
    barcode: str | None
    description: str
    ncm: str | None
    cfop: str | None
    unit: str
    quantity: Decimal
    unit_price: Decimal
    total_price: Decimal


class FiscalDocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    transaction_id: uuid.UUID
    access_key: str
    document_number: str
    series: str
    issuer_name: str
    issuer_tax_id: str | None
    issued_at: datetime
    total_amount: Decimal
    currency: str
    xml_sha256: str
    status: str
    created_at: datetime
    items: list[FiscalDocumentItemResponse] = Field(default_factory=list)


class InventoryProductResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    barcode: str | None
    unit: str
    on_hand_quantity: Decimal
    average_unit_cost: Decimal
    updated_at: datetime



class InventoryConsumptionCreate(BaseModel):
    quantity: Decimal
    occurred_at: datetime
    idempotency_key: str

