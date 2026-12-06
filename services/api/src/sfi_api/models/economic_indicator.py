import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, Index, Numeric, String, UniqueConstraint, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from sfi_api.models.base import Base


class EconomicIndicatorObservation(Base):
    __tablename__ = "economic_indicator_observations"
    __table_args__ = (
        UniqueConstraint(
            "indicator_code",
            "observation_date",
            name="uq_economic_indicator_observation_date",
        ),
        Index(
            "ix_economic_indicator_observations_code_date",
            "indicator_code",
            "observation_date",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    indicator_code: Mapped[str] = mapped_column(String(40), nullable=False)
    observation_date: Mapped[date] = mapped_column(Date, nullable=False)
    value: Mapped[Decimal] = mapped_column(Numeric(20, 8), nullable=False)
    source_name: Mapped[str] = mapped_column(
        String(100), default="Banco Central do Brasil — SGS", nullable=False
    )
    source_series_code: Mapped[str] = mapped_column(String(20), nullable=False)
    source_url: Mapped[str] = mapped_column(String(500), nullable=False)
    retrieved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
