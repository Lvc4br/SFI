# ruff: noqa: E501
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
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


class InvestmentPosition(Base):
    __tablename__ = "investment_positions"
    __table_args__ = (
        Index("ix_investment_positions_user_asset_type", "user_id", "asset_type"),
        ForeignKeyConstraint(
            ["patrimony_item_id", "user_id"],
            ["patrimony_items.id", "patrimony_items.user_id"],
            name="fk_investment_positions_patrimony_owner",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("id", "user_id", name="uq_investment_positions_id_user"),
        UniqueConstraint("user_id", "patrimony_item_id", name="uq_investment_positions_patrimony"),
        UniqueConstraint("user_id", "idempotency_key", name="uq_investment_positions_idempotency"),
        CheckConstraint("quantity >= 0", name="ck_investment_positions_quantity_nonnegative"),
        CheckConstraint("average_cost_unit >= 0", name="ck_investment_positions_cost_nonnegative"),
        CheckConstraint("initial_quantity > 0", name="ck_investment_positions_initial_quantity_positive"),
        CheckConstraint("initial_average_cost_unit >= 0", name="ck_investment_positions_initial_cost_nonnegative"),
        CheckConstraint("current_price_unit >= 0", name="ck_investment_positions_price_nonnegative"),
        CheckConstraint(
            "asset_type IN ('stock','etf','reit','fixed_income','fund','crypto','other')",
            name="ck_investment_positions_asset_type",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    patrimony_item_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    symbol: Mapped[str | None] = mapped_column(String(24))
    asset_type: Mapped[str] = mapped_column(String(20), nullable=False)
    market: Mapped[str | None] = mapped_column(String(60))
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)
    tracking_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    initial_quantity: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)
    initial_average_cost_unit: Mapped[Decimal] = mapped_column(Numeric(20, 8), nullable=False)
    average_cost_unit: Mapped[Decimal] = mapped_column(Numeric(20, 8), nullable=False)
    current_price_unit: Mapped[Decimal] = mapped_column(Numeric(20, 8), nullable=False)
    price_date: Mapped[date] = mapped_column(Date, nullable=False)
    price_source: Mapped[str] = mapped_column(String(100), nullable=False)
    price_source_url: Mapped[str | None] = mapped_column(String(500))
    notes: Mapped[str | None] = mapped_column(String(500))
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class InvestmentValuation(Base):
    __tablename__ = "investment_valuations"
    __table_args__ = (
        Index("ix_investment_valuations_user_position_date", "user_id", "position_id", "price_date"),
        ForeignKeyConstraint(
            ["position_id", "user_id"],
            ["investment_positions.id", "investment_positions.user_id"],
            name="fk_investment_valuations_position_owner",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("id", "user_id", name="uq_investment_valuations_id_user"),
        UniqueConstraint("user_id", "idempotency_key", name="uq_investment_valuations_idempotency"),
        CheckConstraint("unit_price >= 0", name="ck_investment_valuations_price_nonnegative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    position_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(20, 8), nullable=False)
    price_date: Mapped[date] = mapped_column(Date, nullable=False)
    source: Mapped[str] = mapped_column(String(100), nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(500))
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class InvestmentEvent(Base):
    __tablename__ = "investment_events"
    __table_args__ = (
        Index("ix_investment_events_user_position_occurred", "user_id", "position_id", "occurred_at"),
        ForeignKeyConstraint(
            ["position_id", "user_id"],
            ["investment_positions.id", "investment_positions.user_id"],
            name="fk_investment_events_position_owner",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["transaction_id", "user_id"],
            ["transactions.id", "transactions.user_id"],
            name="fk_investment_events_transaction_owner",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("id", "user_id", name="uq_investment_events_id_user"),
        UniqueConstraint("user_id", "idempotency_key", name="uq_investment_events_idempotency"),
        UniqueConstraint("transaction_id", "user_id", name="uq_investment_events_transaction"),
        CheckConstraint("event_type IN ('purchase','sale','dividend','interest')", name="ck_investment_events_type"),
        CheckConstraint("gross_amount >= 0", name="ck_investment_events_gross_nonnegative"),
        CheckConstraint("fees >= 0 AND taxes >= 0", name="ck_investment_events_costs_nonnegative"),
        CheckConstraint("net_amount >= 0", name="ck_investment_events_net_nonnegative"),
        CheckConstraint(
            "((event_type IN ('purchase','sale') AND quantity > 0 AND unit_price >= 0) OR "
            "(event_type IN ('dividend','interest') AND quantity IS NULL AND unit_price IS NULL))",
            name="ck_investment_events_quantity_price",
        ),
        CheckConstraint(
            "(event_type = 'purchase' AND net_amount = gross_amount + fees + taxes) OR "
            "(event_type IN ('sale','dividend','interest') AND net_amount = gross_amount - fees - taxes)",
            name="ck_investment_events_net_calculation",
        ),
        CheckConstraint(
            "(event_type = 'sale' AND realized_gain IS NOT NULL) OR "
            "(event_type <> 'sale' AND realized_gain IS NULL)",
            name="ck_investment_events_realized_gain",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    position_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    event_type: Mapped[str] = mapped_column(String(20), nullable=False)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(24, 8))
    unit_price: Mapped[Decimal | None] = mapped_column(Numeric(20, 8))
    gross_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    fees: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0.00"), server_default="0", nullable=False)
    taxes: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0.00"), server_default="0", nullable=False)
    net_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    realized_gain: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    transaction_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source: Mapped[str] = mapped_column(String(100), nullable=False)
    notes: Mapped[str | None] = mapped_column(String(500))
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
