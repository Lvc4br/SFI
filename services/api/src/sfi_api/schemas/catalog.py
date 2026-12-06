import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

UNITS = {"un", "kg", "g", "l", "ml"}


def clean_optional(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


class CatalogProductCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    brand: str | None = Field(default=None, max_length=100)
    category: str | None = Field(default=None, max_length=80)
    barcode: str | None = Field(default=None, min_length=8, max_length=14)
    notes: str | None = Field(default=None, max_length=500)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Informe o nome do produto.")
        return value

    @field_validator("brand", "category", "barcode", "notes")
    @classmethod
    def clean_fields(cls, value: str | None) -> str | None:
        return clean_optional(value)


class CatalogProductUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    brand: str | None = Field(default=None, max_length=100)
    category: str | None = Field(default=None, max_length=80)
    barcode: str | None = Field(default=None, min_length=8, max_length=14)
    notes: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Informe o nome do produto.")
        return value

    @field_validator("brand", "category", "barcode", "notes")
    @classmethod
    def clean_fields(cls, value: str | None) -> str | None:
        return clean_optional(value)


class CatalogVariantCreate(BaseModel):
    variant_name: str = Field(min_length=1, max_length=120)
    barcode: str | None = Field(default=None, min_length=8, max_length=14)
    package_quantity: Decimal = Field(gt=0, max_digits=14, decimal_places=3)
    package_unit: str

    @field_validator("variant_name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Informe a descrição da variante.")
        return value

    @field_validator("barcode")
    @classmethod
    def clean_barcode(cls, value: str | None) -> str | None:
        return clean_optional(value)

    @field_validator("package_unit")
    @classmethod
    def validate_unit(cls, value: str) -> str:
        value = value.strip().lower()
        if value not in UNITS:
            raise ValueError("Unidade inválida. Use un, kg, g, l ou ml.")
        return value


class CatalogVariantResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    product_id: uuid.UUID
    variant_name: str
    barcode: str | None
    package_quantity: Decimal
    package_unit: str
    is_active: bool
    created_at: datetime


class CatalogProductResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    brand: str | None
    category: str | None
    barcode: str | None
    notes: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime
    variants: list[CatalogVariantResponse] = Field(default_factory=list)


class CatalogPriceObservationCreate(BaseModel):
    purchase_quantity: Decimal = Field(gt=0, max_digits=14, decimal_places=3)
    total_price: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    observed_at: datetime | None = None
    note: str | None = Field(default=None, max_length=240)

    @field_validator("observed_at")
    @classmethod
    def require_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("A data da observação precisa conter fuso horário.")
        return value

    @field_validator("note")
    @classmethod
    def clean_note(cls, value: str | None) -> str | None:
        return clean_optional(value)


class CatalogPriceObservationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    product_id: uuid.UUID
    variant_id: uuid.UUID
    observed_at: datetime
    purchase_quantity: Decimal
    total_price: Decimal
    normalized_quantity: Decimal
    normalized_unit: str
    normalized_unit_price: Decimal
    source_type: str
    fiscal_document_item_id: uuid.UUID | None
    source_quantity: Decimal | None
    source_unit: str | None
    note: str | None
    created_at: datetime


class CatalogPriceComparisonVariant(BaseModel):
    variant_id: uuid.UUID
    variant_name: str
    package_quantity: Decimal
    package_unit: str
    observation_count: int
    latest_observed_at: datetime | None
    latest_total_price: Decimal | None
    latest_unit_price: Decimal | None
    median_unit_price: Decimal | None
    best_value: bool = False


class CatalogPriceComparisonGroup(BaseModel):
    normalized_unit: str
    variants: list[CatalogPriceComparisonVariant]


class CatalogPriceComparisonResponse(BaseModel):
    product_id: uuid.UUID
    window_days: int
    groups: list[CatalogPriceComparisonGroup]



class CatalogPriceSuggestionResponse(BaseModel):
    product_id: uuid.UUID
    variant_id: uuid.UUID
    observation_count: int
    window_days: int
    median_package_price: Decimal | None
    latest_package_price: Decimal | None
    latest_observed_at: datetime | None
