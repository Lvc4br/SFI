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
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from sfi_api.models.base import Base


class InvestmentAsset(Base):
    __tablename__ = "investment_assets"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_investment_assets_id_user"),
        UniqueConstraint("user_id", "symbol", name="uq_investment_assets_user_symbol"),
        CheckConstraint("asset_type IN ('stock','etf','reit','bond','fund','crypto','other')", name="ck_investment_assets_type"),
        CheckConstraint("quantity >= 0", name="ck_investment_assets_quantity_nonnegative"),
        CheckConstraint("average_cost >= 0", name="ck_investment_assets_cost_nonnegative"),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    symbol: Mapped[str] = mapped_column(String(24), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    asset_type: Mapped[str] = mapped_column(String(16), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="BRL", nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(20, 8), default=Decimal("0"), nullable=False)
    average_cost: Mapped[Decimal] = mapped_column(Numeric(20, 8), default=Decimal("0"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class InvestmentTransaction(Base):
    __tablename__ = "investment_transactions"
    __table_args__ = (
        ForeignKeyConstraint(["asset_id", "user_id"], ["investment_assets.id", "investment_assets.user_id"], name="fk_investment_transactions_asset_owner", ondelete="RESTRICT"),
        ForeignKeyConstraint(["account_id", "user_id"], ["accounts.id", "accounts.user_id"], name="fk_investment_transactions_account_owner", ondelete="RESTRICT"),
        ForeignKeyConstraint(["ledger_transaction_id", "user_id"], ["transactions.id", "transactions.user_id"], name="fk_investment_transactions_ledger_owner", ondelete="RESTRICT"),
        UniqueConstraint("user_id", "idempotency_key", name="uq_investment_transaction_idempotency"),
        UniqueConstraint("ledger_transaction_id", "user_id", name="uq_investment_transaction_ledger"),
        CheckConstraint("transaction_type IN ('buy','sell')", name="ck_investment_transaction_type"),
        CheckConstraint("quantity > 0", name="ck_investment_transaction_quantity_positive"),
        CheckConstraint("unit_price > 0 AND fees >= 0 AND total_amount > 0", name="ck_investment_transaction_amounts"),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    asset_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    account_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    ledger_transaction_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    transaction_type: Mapped[str] = mapped_column(String(8), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(20, 8), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(20, 8), nullable=False)
    fees: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0"), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    realized_gain: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MarketQuote(Base):
    __tablename__ = "market_quotes"
    __table_args__ = (
        ForeignKeyConstraint(["asset_id", "user_id"], ["investment_assets.id", "investment_assets.user_id"], name="fk_market_quotes_asset_owner", ondelete="RESTRICT"),
        UniqueConstraint("user_id", "asset_id", "as_of", name="uq_market_quote_timestamp"),
        CheckConstraint("price > 0", name="ck_market_quote_price_positive"),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    asset_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(20, 8), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    source: Mapped[str] = mapped_column(String(80), nullable=False)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class EconomicIndicator(Base):
    __tablename__ = "economic_indicators"
    __table_args__ = (
        UniqueConstraint("user_id", "indicator_code", "reference_date", name="uq_economic_indicator_reference"),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    indicator_code: Mapped[str] = mapped_column(String(32), nullable=False)
    indicator_name: Mapped[str] = mapped_column(String(100), nullable=False)
    value: Mapped[Decimal] = mapped_column(Numeric(20, 8), nullable=False)
    unit: Mapped[str] = mapped_column(String(24), nullable=False)
    reference_date: Mapped[date] = mapped_column(Date, nullable=False)
    source: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
