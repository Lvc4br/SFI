# ruff: noqa: E501
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint, Date, DateTime, ForeignKey, ForeignKeyConstraint, Numeric,
    SmallInteger, String, UniqueConstraint, Uuid, func,
)
from sqlalchemy.orm import Mapped, mapped_column

from sfi_api.models.base import Base


class Debt(Base):
    __tablename__ = "debts"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_debts_id_user"),
        CheckConstraint("original_amount > 0", name="ck_debts_original_positive"),
        CheckConstraint("current_balance >= 0 AND current_balance <= original_amount", name="ck_debts_balance_range"),
        CheckConstraint("interest_rate_apr IS NULL OR interest_rate_apr >= 0", name="ck_debts_interest_nonnegative"),
        CheckConstraint("due_day IS NULL OR due_day BETWEEN 1 AND 31", name="ck_debts_due_day"),
        CheckConstraint("status IN ('active','paid','archived')", name="ck_debts_status"),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    creditor: Mapped[str | None] = mapped_column(String(100))
    debt_type: Mapped[str] = mapped_column(String(24), nullable=False)
    original_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    current_balance: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="BRL", nullable=False)
    interest_rate_apr: Mapped[Decimal | None] = mapped_column(Numeric(8, 4))
    due_day: Mapped[int | None] = mapped_column(SmallInteger)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    target_end_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(12), default="active", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class DebtPayment(Base):
    __tablename__ = "debt_payments"
    __table_args__ = (
        ForeignKeyConstraint(["debt_id", "user_id"], ["debts.id", "debts.user_id"], name="fk_debt_payments_debt_owner", ondelete="RESTRICT"),
        ForeignKeyConstraint(["account_id", "user_id"], ["accounts.id", "accounts.user_id"], name="fk_debt_payments_account_owner", ondelete="RESTRICT"),
        ForeignKeyConstraint(["transaction_id", "user_id"], ["transactions.id", "transactions.user_id"], name="fk_debt_payments_transaction_owner", ondelete="RESTRICT"),
        UniqueConstraint("user_id", "idempotency_key", name="uq_debt_payment_idempotency"),
        UniqueConstraint("transaction_id", "user_id", name="uq_debt_payment_transaction"),
        CheckConstraint("amount > 0", name="ck_debt_payments_amount_positive"),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    debt_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    account_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    transaction_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class SavingsGoal(Base):
    __tablename__ = "savings_goals"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_savings_goals_id_user"),
        ForeignKeyConstraint(["target_account_id", "user_id"], ["accounts.id", "accounts.user_id"], name="fk_savings_goals_target_account_owner", ondelete="RESTRICT"),
        CheckConstraint("target_amount > 0", name="ck_savings_goals_target_positive"),
        CheckConstraint("current_amount >= 0", name="ck_savings_goals_current_nonnegative"),
        CheckConstraint("status IN ('active','completed','archived')", name="ck_savings_goals_status"),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    target_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    current_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0.00"), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="BRL", nullable=False)
    target_date: Mapped[date | None] = mapped_column(Date)
    target_account_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    status: Mapped[str] = mapped_column(String(12), default="active", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class GoalContribution(Base):
    __tablename__ = "goal_contributions"
    __table_args__ = (
        ForeignKeyConstraint(["goal_id", "user_id"], ["savings_goals.id", "savings_goals.user_id"], name="fk_goal_contributions_goal_owner", ondelete="RESTRICT"),
        ForeignKeyConstraint(["source_account_id", "user_id"], ["accounts.id", "accounts.user_id"], name="fk_goal_contributions_source_owner", ondelete="RESTRICT"),
        ForeignKeyConstraint(["destination_account_id", "user_id"], ["accounts.id", "accounts.user_id"], name="fk_goal_contributions_destination_owner", ondelete="RESTRICT"),
        ForeignKeyConstraint(["transfer_id", "user_id"], ["transfers.id", "transfers.user_id"], name="fk_goal_contributions_transfer_owner", ondelete="RESTRICT"),
        UniqueConstraint("user_id", "idempotency_key", name="uq_goal_contribution_idempotency"),
        UniqueConstraint("transfer_id", "user_id", name="uq_goal_contribution_transfer"),
        CheckConstraint("amount > 0", name="ck_goal_contributions_amount_positive"),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    goal_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    source_account_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    destination_account_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    transfer_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class PatrimonyItem(Base):
    __tablename__ = "patrimony_items"
    __table_args__ = (
        CheckConstraint("item_type IN ('asset','liability')", name="ck_patrimony_item_type"),
        CheckConstraint("current_value >= 0", name="ck_patrimony_value_nonnegative"),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    item_type: Mapped[str] = mapped_column(String(12), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    current_value: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="BRL", nullable=False)
    valuation_date: Mapped[date] = mapped_column(Date, nullable=False)
    notes: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
