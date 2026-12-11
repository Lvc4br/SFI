"""Immutable, tenant-scoped observations received from approved quote providers."""
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from sfi_api.models.base import Base


class InvestmentQuoteObservation(Base):
    __tablename__ = "investment_quote_observations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["position_id", "user_id"],
            ["investment_positions.id", "investment_positions.user_id"],
            name="fk_investment_quote_observations_position_owner",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["instrument_mapping_id", "user_id"],
            ["investment_instrument_mappings.id", "investment_instrument_mappings.user_id"],
            name="fk_investment_quote_observations_mapping_owner",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "user_id", "provider", "provider_instrument_id", "market_timestamp",
            "price_kind", "currency",
            name="uq_investment_quote_observations_market_identity",
        ),
        UniqueConstraint("user_id", "idempotency_key", name="uq_investment_quote_observations_idempotency"),
        CheckConstraint("unit_price > 0", name="ck_investment_quote_observations_price_positive"),
        CheckConstraint("price_kind IN ('real_time','delayed','close','indicative')", name="ck_investment_quote_observations_price_kind"),
        CheckConstraint("quality IN ('valid','stale','review_required')", name="ck_investment_quote_observations_quality"),
        CheckConstraint("is_sandbox = false", name="ck_investment_quote_observations_not_sandbox"),
        Index("ix_investment_quote_observations_position_market_time", "user_id", "position_id", "market_timestamp"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    position_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    instrument_mapping_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    provider_instrument_id: Mapped[str] = mapped_column(String(120), nullable=False)
    symbol: Mapped[str] = mapped_column(String(24), nullable=False)
    market: Mapped[str] = mapped_column(String(60), nullable=False)
    asset_type: Mapped[str] = mapped_column(String(20), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(20, 8), nullable=False)
    market_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    price_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    adapter_version: Mapped[str] = mapped_column(String(40), nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(500))
    quality: Mapped[str] = mapped_column(String(20), nullable=False, default="valid", server_default="valid")
    is_sandbox: Mapped[bool] = mapped_column(default=False, server_default="false", nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(64), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
