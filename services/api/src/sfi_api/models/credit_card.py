# ruff: noqa: E501
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Numeric,
    SmallInteger,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from sfi_api.models.base import Base


class CreditCard(Base):
    __tablename__ = "credit_cards"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_credit_cards_id_user"),
        UniqueConstraint("user_id", "account_id", name="uq_credit_cards_user_account"),
        ForeignKeyConstraint(["account_id", "user_id"], ["accounts.id", "accounts.user_id"], name="fk_credit_cards_account_owner", ondelete="RESTRICT"),
        CheckConstraint("credit_limit > 0", name="ck_credit_cards_limit_positive"),
        CheckConstraint("closing_day BETWEEN 1 AND 31", name="ck_credit_cards_closing_day"),
        CheckConstraint("due_day BETWEEN 1 AND 31", name="ck_credit_cards_due_day"),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    account_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    credit_limit: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    closing_day: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    due_day: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="America/Sao_Paulo", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class CreditCardInvoice(Base):
    __tablename__ = "credit_card_invoices"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_credit_card_invoices_id_user"),
        UniqueConstraint("user_id", "credit_card_id", "period", name="uq_credit_card_invoice_period"),
        ForeignKeyConstraint(["credit_card_id", "user_id"], ["credit_cards.id", "credit_cards.user_id"], name="fk_credit_card_invoices_card_owner", ondelete="RESTRICT"),
        CheckConstraint("status IN ('open','closed','partially_paid','paid')", name="ck_credit_card_invoice_status"),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    credit_card_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    period: Mapped[str] = mapped_column(String(7), nullable=False)
    closing_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="open", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class CreditCardPurchase(Base):
    __tablename__ = "credit_card_purchases"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_credit_card_purchases_id_user"),
        UniqueConstraint("user_id", "idempotency_key", name="uq_credit_card_purchase_idempotency"),
        ForeignKeyConstraint(["credit_card_id", "user_id"], ["credit_cards.id", "credit_cards.user_id"], name="fk_credit_card_purchases_card_owner", ondelete="RESTRICT"),
        ForeignKeyConstraint(["invoice_id", "user_id"], ["credit_card_invoices.id", "credit_card_invoices.user_id"], name="fk_credit_card_purchases_invoice_owner", ondelete="RESTRICT"),
        ForeignKeyConstraint(["category_id", "user_id"], ["categories.id", "categories.user_id"], name="fk_credit_card_purchases_category_owner", ondelete="RESTRICT"),
        CheckConstraint("total_amount > 0", name="ck_credit_card_purchase_amount_positive"),
        CheckConstraint("installment_count BETWEEN 1 AND 60", name="ck_credit_card_purchase_installments"),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    credit_card_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    invoice_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    category_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    description: Mapped[str] = mapped_column(String(160), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    installment_count: Mapped[int] = mapped_column(SmallInteger, default=1, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class CreditCardInstallment(Base):
    __tablename__ = "credit_card_installments"
    __table_args__ = (
        ForeignKeyConstraint(["purchase_id", "user_id"], ["credit_card_purchases.id", "credit_card_purchases.user_id"], name="fk_credit_card_installments_purchase_owner", ondelete="RESTRICT"),
        ForeignKeyConstraint(["invoice_id", "user_id"], ["credit_card_invoices.id", "credit_card_invoices.user_id"], name="fk_credit_card_installments_invoice_owner", ondelete="RESTRICT"),
        UniqueConstraint("user_id", "purchase_id", "installment_number", name="uq_credit_card_installment_number"),
        CheckConstraint("installment_number BETWEEN 1 AND 60", name="ck_credit_card_installment_number"),
        CheckConstraint("amount > 0", name="ck_credit_card_installment_amount_positive"),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    purchase_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    invoice_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    installment_number: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class CreditCardInvoicePayment(Base):
    __tablename__ = "credit_card_invoice_payments"
    __table_args__ = (
        ForeignKeyConstraint(["invoice_id", "user_id"], ["credit_card_invoices.id", "credit_card_invoices.user_id"], name="fk_credit_card_payments_invoice_owner", ondelete="RESTRICT"),
        ForeignKeyConstraint(["source_account_id", "user_id"], ["accounts.id", "accounts.user_id"], name="fk_credit_card_payments_source_owner", ondelete="RESTRICT"),
        ForeignKeyConstraint(["transfer_id", "user_id"], ["transfers.id", "transfers.user_id"], name="fk_credit_card_payments_transfer_owner", ondelete="RESTRICT"),
        UniqueConstraint("user_id", "idempotency_key", name="uq_credit_card_payment_idempotency"),
        UniqueConstraint("user_id", "reversal_idempotency_key", name="uq_credit_card_payment_reversal_idempotency"),
        ForeignKeyConstraint(["reversal_transfer_id", "user_id"], ["transfers.id", "transfers.user_id"], name="fk_credit_card_payment_reversal_transfer_owner", ondelete="RESTRICT"),
        CheckConstraint("amount > 0", name="ck_credit_card_payment_amount_positive"),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    invoice_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    source_account_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    transfer_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reversed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reversal_idempotency_key: Mapped[str | None] = mapped_column(String(100), nullable=True)
    reversal_transfer_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
