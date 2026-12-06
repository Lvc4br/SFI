from datetime import date, datetime  # noqa: I001
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


PANTRY_UNITS = {"un", "kg", "g", "l", "ml"}


def normalize_optional_unit(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip().lower()
    if value not in PANTRY_UNITS:
        raise ValueError("Unidade inválida. Use un, kg, g, l ou ml.")
    return value


class PantryProductCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    base_unit: str
    minimum_quantity: Decimal = Field(default=Decimal("0"), ge=0, max_digits=14, decimal_places=3)
    location: str | None = Field(default=None, max_length=80)

    @field_validator("name", "location")
    @classmethod
    def trim_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("O texto não pode ficar vazio.")
        return value

    @field_validator("base_unit")
    @classmethod
    def validate_unit(cls, value: str) -> str:
        value = value.strip().lower()
        if value not in PANTRY_UNITS:
            raise ValueError("Unidade inválida. Use un, kg, g, l ou ml.")
        return value


class PantryStockInput(BaseModel):
    quantity: Decimal = Field(gt=0, max_digits=14, decimal_places=3)
    unit: str | None = None
    expires_on: date | None = None
    lot_code: str | None = Field(default=None, max_length=60)
    unit_cost: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=4)
    note: str | None = Field(default=None, max_length=240)
    idempotency_key: str = Field(min_length=16, max_length=100)
    occurred_at: datetime

    @field_validator("lot_code", "note")
    @classmethod
    def trim_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            return None
        return value

    @field_validator("unit")
    @classmethod
    def validate_optional_unit(cls, value: str | None) -> str | None:
        return normalize_optional_unit(value)

    @field_validator("occurred_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("A data precisa conter fuso horário.")
        return value


class PantryStockOutput(BaseModel):
    quantity: Decimal = Field(gt=0, max_digits=14, decimal_places=3)
    unit: str | None = None
    note: str | None = Field(default=None, max_length=240)
    idempotency_key: str = Field(min_length=16, max_length=100)
    occurred_at: datetime

    @field_validator("note")
    @classmethod
    def trim_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("unit")
    @classmethod
    def validate_optional_unit(cls, value: str | None) -> str | None:
        return normalize_optional_unit(value)

    @field_validator("occurred_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("A data precisa conter fuso horário.")
        return value


class PantryLotResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    lot_code: str | None
    expires_on: date | None
    quantity_remaining: Decimal
    unit_cost: Decimal | None
    created_at: datetime


class PantryProductResponse(BaseModel):
    id: UUID
    name: str
    base_unit: str
    minimum_quantity: Decimal
    location: str | None
    is_active: bool
    current_quantity: Decimal
    available_quantity: Decimal
    expired_quantity: Decimal
    low_stock: bool
    lots: list[PantryLotResponse]
    created_at: datetime


class PantryMovementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    operation_id: UUID
    product_id: UUID
    lot_id: UUID
    quantity_delta: Decimal
    created_at: datetime


class PantryOperationResponse(BaseModel):
    id: UUID
    product_id: UUID
    operation_type: str
    quantity: Decimal
    input_quantity: Decimal | None
    input_unit: str | None
    fiscal_document_item_id: UUID | None
    note: str | None
    occurred_at: datetime
    movements: list[PantryMovementResponse]


class PantryExpiryAlertResponse(BaseModel):
    product_id: UUID
    product_name: str
    base_unit: str
    lot_id: UUID
    lot_code: str | None
    expires_on: date
    quantity_remaining: Decimal
    days_until_expiry: int
    status: str


class PantryAdjustmentInput(BaseModel):
    quantity_delta: Decimal = Field(max_digits=14, decimal_places=3)
    unit: str | None = None
    reason: str = Field(min_length=5, max_length=240)
    lot_id: UUID | None = None
    idempotency_key: str = Field(min_length=16, max_length=100)
    occurred_at: datetime

    @field_validator("quantity_delta")
    @classmethod
    def require_nonzero_delta(cls, value: Decimal) -> Decimal:
        if value == 0:
            raise ValueError("A variação do ajuste não pode ser zero.")
        return value

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 5:
            raise ValueError("Informe um motivo com pelo menos cinco caracteres.")
        return value

    @field_validator("unit")
    @classmethod
    def validate_optional_unit(cls, value: str | None) -> str | None:
        return normalize_optional_unit(value)

    @field_validator("occurred_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("A data precisa conter fuso horário.")
        return value



class PantryFiscalReceiveInput(BaseModel):
    product_id: UUID
    unit: str | None = None
    expires_on: date | None = None
    lot_code: str | None = Field(default=None, max_length=60)
    occurred_at: datetime | None = None

    @field_validator("unit")
    @classmethod
    def validate_optional_unit(cls, value: str | None) -> str | None:
        return normalize_optional_unit(value)

    @field_validator("occurred_at")
    @classmethod
    def validate_optional_datetime(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("A data precisa conter fuso horário.")
        return value

    @field_validator("lot_code")
    @classmethod
    def clean_lot_code(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None



class PantryFiscalConsumeInput(BaseModel):
    product_id: UUID
    unit: str | None = None
    occurred_at: datetime | None = None

    @field_validator("unit")
    @classmethod
    def validate_optional_unit(cls, value: str | None) -> str | None:
        return normalize_optional_unit(value)

    @field_validator("occurred_at")
    @classmethod
    def validate_optional_datetime(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("A data precisa conter fuso horário.")
        return value


class PantryNotificationPreferencesInput(BaseModel):
    low_stock_enabled: bool = True
    expiry_enabled: bool = True
    restock_enabled: bool = True
    expiry_window_days: int = Field(default=30, ge=1, le=365)
    consumption_window_days: int = Field(default=30, ge=7, le=180)
    lead_time_days: int = Field(default=7, ge=1, le=90)
    target_stock_days: int = Field(default=30, ge=1, le=180)


class PantryNotificationPreferencesResponse(PantryNotificationPreferencesInput):
    model_config = ConfigDict(from_attributes=True)
    updated_at: datetime | None = None


class PantryRestockEstimateResponse(BaseModel):
    product_id: UUID
    product_name: str
    base_unit: str
    available_quantity: Decimal
    minimum_quantity: Decimal
    average_daily_consumption: Decimal
    consumption_operations: int
    days_until_stockout: Decimal | None
    recommended_quantity: Decimal | None
    lead_time_days: int
    target_stock_days: int
    status: str



class FiscalReturnReviewInput(BaseModel):
    original_document_item_id: UUID
    unit: str
    decision: Literal["quarantined", "restocked", "discarded"]
    received_at: datetime
    lot_mode: Literal["original", "new"] | None = None
    expires_on: date | None = None
    expiry_verified: bool = False
    lot_code: str | None = Field(default=None, max_length=60)
    note: str | None = Field(default=None, max_length=240)

    @field_validator("received_at")
    @classmethod
    def require_received_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("A data de recebimento precisa conter fuso horário.")
        return value

    @field_validator("unit")
    @classmethod
    def validate_unit(cls, value: str) -> str:
        normalized = normalize_optional_unit(value)
        if normalized is None:
            raise ValueError("Selecione uma unidade compatível.")
        return normalized

    @field_validator("lot_code", "note")
    @classmethod
    def clean_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None

    @field_validator("note")
    @classmethod
    def require_note_for_non_restock(cls, value: str | None, info):
        if info.data.get("decision") in {"quarantined", "discarded"} and not value:
            raise ValueError("Informe o motivo da quarentena ou descarte.")
        return value

    @field_validator("lot_mode")
    @classmethod
    def require_restock_lot_mode(cls, value: str | None, info):
        if info.data.get("decision") == "restocked" and value is None:
            raise ValueError("Escolha o destino do lote para reintegração.")
        return value

    @field_validator("expiry_verified")
    @classmethod
    def require_verified_expiry_for_restock(cls, value: bool, info):
        if info.data.get("decision") == "restocked" and not value:
            raise ValueError("Confirme que a validade foi verificada antes de reintegrar.")
        return value


class FiscalReturnResolveInput(BaseModel):
    decision: Literal["restocked", "discarded"]
    lot_mode: Literal["original", "new"] | None = None
    expires_on: date | None = None
    expiry_verified: bool = False
    lot_code: str | None = Field(default=None, max_length=60)
    note: str | None = Field(default=None, max_length=240)

    @field_validator("lot_code", "note")
    @classmethod
    def clean_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None

    @field_validator("note")
    @classmethod
    def require_discard_note(cls, value: str | None, info):
        if info.data.get("decision") == "discarded" and not value:
            raise ValueError("Informe o motivo do descarte.")
        return value

    @field_validator("lot_mode")
    @classmethod
    def require_restock_lot_mode(cls, value: str | None, info):
        if info.data.get("decision") == "restocked" and value is None:
            raise ValueError("Escolha o destino do lote para reintegração.")
        return value

    @field_validator("expiry_verified")
    @classmethod
    def require_verified_expiry_for_restock(cls, value: bool, info):
        if info.data.get("decision") == "restocked" and not value:
            raise ValueError("Confirme que a validade foi verificada antes de reintegrar.")
        return value


class FiscalReturnReviewResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    return_document_item_id: UUID
    original_document_item_id: UUID
    original_operation_id: UUID
    product_id: UUID
    target_lot_id: UUID | None
    decision: str
    quantity: Decimal
    input_quantity: Decimal
    input_unit: str
    review_note: str | None
    received_at: datetime
    reviewed_at: datetime
    resolved_at: datetime | None


class FiscalReturnCandidateResponse(BaseModel):
    original_document_item_id: UUID
    line_number: int
    description: str
    product_id: UUID
    product_name: str
    base_unit: str
    original_quantity: Decimal
    already_returned: Decimal
    remaining_quantity: Decimal
