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


class AccountReconciliation(Base):
    __tablename__ = "account_reconciliations"
    __table_args__ = (
        ForeignKeyConstraint(["account_id", "user_id"], ["accounts.id", "accounts.user_id"], name="fk_account_reconciliations_account_owner", ondelete="RESTRICT"),
        UniqueConstraint("id", "user_id", name="uq_account_reconciliations_id_user"),
        UniqueConstraint("user_id", "account_id", "source_hash", name="uq_account_reconciliation_source_hash"),
        CheckConstraint("period_end >= period_start", name="ck_account_reconciliation_period"),
        CheckConstraint("status IN ('draft','completed')", name="ck_account_reconciliation_status"),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    account_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    opening_balance: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    closing_balance: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    source_hash: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(12), default="draft", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ReconciliationItem(Base):
    __tablename__ = "reconciliation_items"
    __table_args__ = (
        ForeignKeyConstraint(["reconciliation_id", "user_id"], ["account_reconciliations.id", "account_reconciliations.user_id"], name="fk_reconciliation_items_header_owner", ondelete="RESTRICT"),
        ForeignKeyConstraint(["transaction_id", "user_id"], ["transactions.id", "transactions.user_id"], name="fk_reconciliation_items_transaction_owner", ondelete="RESTRICT"),
        ForeignKeyConstraint(["suggested_transaction_id", "user_id"], ["transactions.id", "transactions.user_id"], name="fk_reconciliation_items_suggested_transaction_owner", ondelete="RESTRICT"),
        UniqueConstraint("id", "user_id", name="uq_reconciliation_items_id_user"),
        UniqueConstraint("reconciliation_id", "external_reference", "user_id", name="uq_reconciliation_item_reference"),
        UniqueConstraint("reconciliation_id", "transaction_id", "user_id", name="uq_reconciliation_item_transaction"),
        CheckConstraint("amount > 0", name="ck_reconciliation_item_amount_positive"),
        CheckConstraint("transaction_type IN ('income','expense')", name="ck_reconciliation_item_type"),
        CheckConstraint("status IN ('matched','unmatched')", name="ck_reconciliation_item_status"),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    reconciliation_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    transaction_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    suggested_transaction_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    external_reference: Mapped[str | None] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(String(180), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    transaction_type: Mapped[str] = mapped_column(String(8), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(12), default="unmatched", nullable=False)
    matched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
