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


class BankStatementImport(Base):
    __tablename__ = "bank_statement_imports"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_bank_statement_imports_id_user"),
        UniqueConstraint(
            "user_id", "account_id", "file_sha256",
            name="uq_bank_statement_imports_file",
        ),
        ForeignKeyConstraint(
            ["account_id", "user_id"],
            ["accounts.id", "accounts.user_id"],
            name="fk_bank_statement_imports_account_owner",
            ondelete="RESTRICT",
        ),
        CheckConstraint("row_count > 0 AND row_count <= 5000", name="ck_bank_statement_imports_row_count"),
        Index("ix_bank_statement_imports_user_created", "user_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    account_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    file_name: Mapped[str] = mapped_column(String(180), nullable=False)
    file_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    row_count: Mapped[int] = mapped_column(nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class BankStatementEntry(Base):
    __tablename__ = "bank_statement_entries"
    __table_args__ = (
        ForeignKeyConstraint(
            ["import_id", "user_id"],
            ["bank_statement_imports.id", "bank_statement_imports.user_id"],
            name="fk_bank_statement_entries_import_owner",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["account_id", "user_id"],
            ["accounts.id", "accounts.user_id"],
            name="fk_bank_statement_entries_account_owner",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["matched_transaction_id", "user_id"],
            ["transactions.id", "transactions.user_id"],
            name="fk_bank_statement_entries_transaction_owner",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "user_id", "account_id", "fingerprint",
            name="uq_bank_statement_entries_fingerprint",
        ),
        UniqueConstraint(
            "matched_transaction_id",
            name="uq_bank_statement_entries_matched_transaction",
        ),
        CheckConstraint("amount > 0", name="ck_bank_statement_entries_amount_positive"),
        CheckConstraint(
            "transaction_type IN ('income','expense')",
            name="ck_bank_statement_entries_type",
        ),
        CheckConstraint(
            "status IN ('unmatched','matched','ignored')",
            name="ck_bank_statement_entries_status",
        ),
        CheckConstraint(
            "(status = 'matched' AND matched_transaction_id IS NOT NULL) OR "
            "(status <> 'matched' AND matched_transaction_id IS NULL)",
            name="ck_bank_statement_entries_match_state",
        ),
        Index(
            "ix_bank_statement_entries_user_account_status_date",
            "user_id", "account_id", "status", "occurred_at",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    import_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    account_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    external_id: Mapped[str | None] = mapped_column(String(120))
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    description: Mapped[str] = mapped_column(String(180), nullable=False)
    transaction_type: Mapped[str] = mapped_column(String(10), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(12), default="unmatched", server_default="unmatched", nullable=False)
    matched_transaction_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    matched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
