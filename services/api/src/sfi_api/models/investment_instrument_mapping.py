from datetime import datetime
from typing import Literal
import uuid

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    func,
    Index,
    String,
    text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from sfi_api.models.base import Base


InstrumentMappingStatus = Literal["candidate", "confirmed", "rejected"]


class InvestmentInstrumentMapping(Base):
    """User-confirmed identity link between a portfolio position and a provider instrument."""

    __tablename__ = "investment_instrument_mappings"
    __table_args__ = (
        ForeignKeyConstraint(
            ["position_id", "user_id"],
            ["investment_positions.id", "investment_positions.user_id"],
            name="fk_investment_instrument_mappings_position_owner",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "user_id",
            "provider",
            "provider_instrument_id",
            name="uq_investment_instrument_mappings_provider_identity",
        ),
        CheckConstraint(
            "status IN ('candidate','confirmed','rejected')",
            name="ck_investment_instrument_mappings_status",
        ),
        CheckConstraint(
            "match_method IN ('symbol_market','manual_review')",
            name="ck_investment_instrument_mappings_match_method",
        ),
        Index(
            "uq_investment_instrument_mappings_confirmed_position_provider",
            "user_id",
            "position_id",
            "provider",
            unique=True,
            postgresql_where=text("status = 'confirmed'"),
            sqlite_where=text("status = 'confirmed'"),
        ),
        Index(
            "ix_investment_instrument_mappings_user_position",
            "user_id",
            "position_id",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    position_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    provider_instrument_id: Mapped[str] = mapped_column(String(120), nullable=False)
    symbol: Mapped[str] = mapped_column(String(24), nullable=False)
    market: Mapped[str] = mapped_column(String(60), nullable=False)
    asset_type: Mapped[str] = mapped_column(String(20), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    match_method: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="candidate", server_default="candidate")
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
