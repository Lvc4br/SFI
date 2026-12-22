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


class Account(Base):
    __tablename__ = "accounts"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_accounts_id_user"),
        Index("ix_accounts_user_created", "user_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    account_type: Mapped[str] = mapped_column(String(20), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="BRL", nullable=False)
    opening_balance: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), default=Decimal("0.00"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Category(Base):
    __tablename__ = "categories"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_categories_id_user"),
        UniqueConstraint("user_id", "name", "category_type", name="uq_categories_user_name_type"),
        Index("ix_categories_user", "user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    category_type: Mapped[str] = mapped_column(String(10), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )



class Transfer(Base):
    __tablename__ = "transfers"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_transfers_id_user"),
        UniqueConstraint("user_id", "idempotency_key", name="uq_transfers_user_idempotency"),
        ForeignKeyConstraint(
            ["source_account_id", "user_id"],
            ["accounts.id", "accounts.user_id"],
            name="fk_transfers_source_account_owner",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["destination_account_id", "user_id"],
            ["accounts.id", "accounts.user_id"],
            name="fk_transfers_destination_account_owner",
            ondelete="RESTRICT",
        ),
        CheckConstraint("amount > 0", name="ck_transfers_amount_positive"),
        CheckConstraint(
            "source_account_id <> destination_account_id",
            name="ck_transfers_distinct_accounts",
        ),
        Index("ix_transfers_user_date", "user_id", "occurred_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    source_account_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    destination_account_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    description: Mapped[str] = mapped_column(String(160), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["account_id", "user_id"],
            ["accounts.id", "accounts.user_id"],
            name="fk_transactions_account_owner",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["category_id", "user_id"],
            ["categories.id", "categories.user_id"],
            name="fk_transactions_category_owner",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("id", "user_id", name="uq_transactions_id_user"),
        UniqueConstraint("user_id", "idempotency_key", name="uq_transactions_user_idempotency"),
        ForeignKeyConstraint(
            ["transfer_id", "user_id"], ["transfers.id", "transfers.user_id"],
            name="fk_transactions_transfer_owner", ondelete="RESTRICT"
        ),
        ForeignKeyConstraint(
            ["reversal_of_transaction_id", "user_id"], ["transactions.id", "transactions.user_id"],
            name="fk_transactions_reversal_owner", ondelete="RESTRICT"
        ),
        ForeignKeyConstraint(
            ["transfer_reversal_id", "user_id"],
            ["transfer_reversals.id", "transfer_reversals.user_id"],
            name="fk_transactions_transfer_reversal_owner",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "user_id", "reversal_of_transaction_id", name="uq_transactions_one_reversal"
        ),
        CheckConstraint("amount > 0", name="ck_transactions_amount_positive"),
        Index("ix_transactions_user_date", "user_id", "occurred_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    account_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    category_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    transfer_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    reversal_of_transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True
    )
    transfer_reversal_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True
    )
    transaction_type: Mapped[str] = mapped_column(String(10), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    description: Mapped[str] = mapped_column(String(160), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Budget(Base):
    __tablename__ = "budgets"
    __table_args__ = (
        ForeignKeyConstraint(
            ["category_id", "user_id"],
            ["categories.id", "categories.user_id"],
            name="fk_budgets_category_owner",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "user_id", "category_id", "period", "currency",
            name="uq_budgets_user_category_period_currency",
        ),
        CheckConstraint("limit_amount > 0", name="ck_budgets_limit_positive"),
        Index("ix_budgets_user_period", "user_id", "period"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    category_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    period: Mapped[str] = mapped_column(String(7), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="BRL", nullable=False)
    limit_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class CreditCard(Base):
    __tablename__ = "credit_cards"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_credit_cards_id_user"),
        UniqueConstraint("user_id", "account_id", name="uq_credit_cards_user_account"),
        ForeignKeyConstraint(
            ["account_id", "user_id"], ["accounts.id", "accounts.user_id"],
            name="fk_credit_cards_account_owner", ondelete="RESTRICT"
        ),
        CheckConstraint("credit_limit > 0", name="ck_credit_cards_limit_positive"),
        CheckConstraint("closing_day BETWEEN 1 AND 31", name="ck_credit_cards_closing_day"),
        CheckConstraint("due_day BETWEEN 1 AND 31", name="ck_credit_cards_due_day"),
        Index("ix_credit_cards_user", "user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    account_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    credit_limit: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    closing_day: Mapped[int] = mapped_column(nullable=False)
    due_day: Mapped[int] = mapped_column(nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="America/Sao_Paulo", server_default="America/Sao_Paulo", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class CreditCardInvoice(Base):
    __tablename__ = "credit_card_invoices"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_credit_card_invoices_id_user"),
        UniqueConstraint("user_id", "credit_card_id", "period_start", name="uq_credit_card_invoice_period"),
        ForeignKeyConstraint(
            ["credit_card_id", "user_id"], ["credit_cards.id", "credit_cards.user_id"],
            name="fk_credit_card_invoices_card_owner", ondelete="RESTRICT"
        ),
        CheckConstraint("period_end >= period_start", name="ck_credit_card_invoice_period"),
        Index("ix_credit_card_invoices_user_due", "user_id", "due_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    credit_card_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    due_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class CreditCardPurchase(Base):
    __tablename__ = "credit_card_purchases"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_credit_card_purchases_id_user"),
        UniqueConstraint("user_id", "idempotency_key", name="uq_credit_card_purchases_idempotency"),
        ForeignKeyConstraint(
            ["credit_card_id", "user_id"], ["credit_cards.id", "credit_cards.user_id"],
            name="fk_credit_card_purchases_card_owner", ondelete="RESTRICT"
        ),
        ForeignKeyConstraint(
            ["category_id", "user_id"], ["categories.id", "categories.user_id"],
            name="fk_credit_card_purchases_category_owner", ondelete="RESTRICT"
        ),
        CheckConstraint("amount > 0", name="ck_credit_card_purchases_amount_positive"),
        CheckConstraint("installments_count BETWEEN 1 AND 48", name="ck_credit_card_purchases_installments"),
        Index("ix_credit_card_purchases_user_date", "user_id", "purchased_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    credit_card_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    category_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    description: Mapped[str] = mapped_column(String(160), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    installments_count: Mapped[int] = mapped_column(nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    purchased_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class CreditCardInstallment(Base):
    __tablename__ = "credit_card_installments"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_credit_card_installments_id_user"),
        UniqueConstraint(
            "id", "user_id", "invoice_id",
            name="uq_credit_card_installments_id_user_invoice",
        ),
        UniqueConstraint("user_id", "purchase_id", "installment_number", name="uq_credit_card_installment_number"),
        ForeignKeyConstraint(
            ["purchase_id", "user_id"], ["credit_card_purchases.id", "credit_card_purchases.user_id"],
            name="fk_credit_card_installments_purchase_owner", ondelete="RESTRICT"
        ),
        ForeignKeyConstraint(
            ["invoice_id", "user_id"], ["credit_card_invoices.id", "credit_card_invoices.user_id"],
            name="fk_credit_card_installments_invoice_owner", ondelete="RESTRICT"
        ),
        CheckConstraint("installment_number > 0", name="ck_credit_card_installment_number"),
        CheckConstraint("amount > 0", name="ck_credit_card_installment_amount"),
        Index("ix_credit_card_installments_invoice", "user_id", "invoice_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    purchase_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    invoice_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    installment_number: Mapped[int] = mapped_column(nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class CreditCardInvoicePayment(Base):
    __tablename__ = "credit_card_invoice_payments"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_credit_card_invoice_payments_id_user"),
        UniqueConstraint("transfer_id", name="uq_credit_card_invoice_payment_transfer"),
        ForeignKeyConstraint(
            ["invoice_id", "user_id"], ["credit_card_invoices.id", "credit_card_invoices.user_id"],
            name="fk_credit_card_invoice_payments_invoice_owner", ondelete="RESTRICT"
        ),
        ForeignKeyConstraint(
            ["transfer_id", "user_id"], ["transfers.id", "transfers.user_id"],
            name="fk_credit_card_invoice_payments_transfer_owner", ondelete="RESTRICT"
        ),
        CheckConstraint("amount > 0", name="ck_credit_card_invoice_payment_amount"),
        Index("ix_credit_card_invoice_payments_invoice", "user_id", "invoice_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    invoice_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    transfer_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reversed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class CreditCardPurchaseReversal(Base):
    __tablename__ = "credit_card_purchase_reversals"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_cc_purchase_reversals_id_user"),
        UniqueConstraint("user_id", "purchase_id", name="uq_cc_purchase_reversal_purchase"),
        UniqueConstraint("user_id", "idempotency_key", name="uq_cc_purchase_reversal_idempotency"),
        ForeignKeyConstraint(
            ["purchase_id", "user_id"],
            ["credit_card_purchases.id", "credit_card_purchases.user_id"],
            name="fk_cc_purchase_reversals_purchase_owner", ondelete="RESTRICT",
        ),
        CheckConstraint("amount > 0", name="ck_cc_purchase_reversal_amount"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    purchase_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    reversed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class CreditCardPurchaseReversalAllocation(Base):
    __tablename__ = "credit_card_purchase_reversal_allocations"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_cc_purchase_reversal_alloc_id_user"),
        UniqueConstraint(
            "user_id", "reversal_id", "installment_id",
            name="uq_cc_purchase_reversal_alloc_installment",
        ),
        ForeignKeyConstraint(
            ["reversal_id", "user_id"],
            ["credit_card_purchase_reversals.id", "credit_card_purchase_reversals.user_id"],
            name="fk_cc_purchase_reversal_alloc_reversal_owner", ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["installment_id", "user_id", "invoice_id"],
            [
                "credit_card_installments.id",
                "credit_card_installments.user_id",
                "credit_card_installments.invoice_id",
            ],
            name="fk_cc_purchase_reversal_alloc_installment_owner", ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["invoice_id", "user_id"],
            ["credit_card_invoices.id", "credit_card_invoices.user_id"],
            name="fk_cc_purchase_reversal_alloc_invoice_owner", ondelete="RESTRICT",
        ),
        CheckConstraint("amount > 0", name="ck_cc_purchase_reversal_alloc_amount"),
        Index("ix_cc_purchase_reversal_alloc_invoice", "user_id", "invoice_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    reversal_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    installment_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    invoice_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
