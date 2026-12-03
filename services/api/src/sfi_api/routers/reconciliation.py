import csv
import hashlib
import io
import uuid
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from sfi_api.database import get_session
from sfi_api.dependencies import get_current_user
from sfi_api.models.bank_reconciliation import BankStatementEntry, BankStatementImport
from sfi_api.models.finance import Account, Transaction
from sfi_api.models.user import User
from sfi_api.schemas.bank_reconciliation import (
    MatchCandidate,
    MatchStatementEntry,
    ReconciliationSummary,
    StatementEntryResponse,
    StatementImportItem,
    StatementImportResponse,
)

router = APIRouter(prefix="/reconciliation", tags=["reconciliation"])


def _parse_amount(raw: str) -> tuple[str, Decimal]:
    value = raw.strip().replace(" ", "")
    if not value:
        raise ValueError
    if "," in value and "." in value:
        if value.rfind(",") > value.rfind("."):
            value = value.replace(".", "").replace(",", ".")
        else:
            value = value.replace(",", "")
    elif "," in value:
        value = value.replace(".", "").replace(",", ".")
    amount = Decimal(value)
    if (
        not amount.is_finite()
        or amount == 0
        or amount.as_tuple().exponent < -2
        or amount.adjusted() > 15
    ):
        raise ValueError
    return ("income" if amount > 0 else "expense", abs(amount))


def _parse_statement_date(raw: str, timezone: ZoneInfo) -> datetime:
    value = raw.strip()
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError
        return parsed.astimezone(UTC)
    except ValueError:
        try:
            day = date.fromisoformat(value)
        except ValueError:
            raise ValueError from None
        return datetime.combine(day, time(12, 0), tzinfo=timezone).astimezone(UTC)


def _fingerprint(
    account_id: uuid.UUID,
    external_id: str | None,
    occurred_at: datetime,
    description: str,
    transaction_type: str,
    amount: Decimal,
) -> str:
    identity = (
        f"external:{external_id.strip()}"
        if external_id and external_id.strip()
        else "|".join((
            occurred_at.isoformat(),
            " ".join(description.casefold().split()),
            transaction_type,
            format(amount, ".2f"),
        ))
    )
    return hashlib.sha256(f"{account_id}:{identity}".encode()).hexdigest()


@router.post(
    "/imports/csv",
    response_model=StatementImportResponse,
    status_code=status.HTTP_201_CREATED,
)
async def import_statement_csv(
    request: Request,
    response: Response,
    account_id: uuid.UUID,
    file_name: str = Query(default="extrato.csv", min_length=1, max_length=180),
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> StatementImportResponse:
    raw = await request.body()
    if not raw or len(raw) > 2_097_152:
        raise HTTPException(status_code=413, detail="O extrato deve ter até 2 MiB.")
    try:
        content = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(status_code=422, detail="O CSV precisa estar em UTF-8.") from None

    account = await session.scalar(
        select(Account).where(Account.id == account_id, Account.user_id == user.id)
    )
    if account is None:
        raise HTTPException(status_code=404, detail="Conta não encontrada.")
    if account.account_type == "credit":
        raise HTTPException(status_code=422, detail="Conciliação de cartões deve usar a área de faturas.")

    digest = hashlib.sha256(raw).hexdigest()
    existing_import = await session.scalar(
        select(BankStatementImport).where(
            BankStatementImport.user_id == user.id,
            BankStatementImport.account_id == account.id,
            BankStatementImport.file_sha256 == digest,
        )
    )
    if existing_import is not None:
        response.status_code = status.HTTP_200_OK
        return StatementImportResponse(
            import_id=existing_import.id,
            rows_processed=existing_import.row_count,
            created=0,
            skipped=existing_import.row_count,
        )

    first_line = content.splitlines()[0] if content.splitlines() else ""
    delimiter = ";" if first_line.count(";") > first_line.count(",") else ","
    reader = csv.DictReader(io.StringIO(content), delimiter=delimiter)
    headers = {(item or "").strip().lower() for item in (reader.fieldnames or [])}
    if not {"date", "description", "amount"}.issubset(headers):
        raise HTTPException(
            status_code=422,
            detail="O CSV precisa conter as colunas date, description e amount.",
        )
    rows = list(reader)
    if not rows or len(rows) > 5000:
        raise HTTPException(status_code=422 if not rows else 413, detail="O extrato deve conter de 1 a 5.000 linhas.")
    timezone_name = request.headers.get("X-Timezone", "UTC")
    try:
        timezone = ZoneInfo(timezone_name)
    except Exception:
        raise HTTPException(status_code=422, detail="Fuso horário inválido.") from None

    parsed_rows: list[dict] = []
    seen: set[str] = set()
    for line, row in enumerate(rows, start=2):
        if None in row or any(value is None for value in row.values()):
            raise HTTPException(status_code=422, detail=f"Linha {line}: número de colunas inválido.")
        normalized = {(key or "").strip().lower(): (value or "").strip() for key, value in row.items()}
        description = normalized.get("description", "").strip()
        if not description or len(description) > 180:
            raise HTTPException(status_code=422, detail=f"Linha {line}: descrição inválida.")
        try:
            occurred_at = _parse_statement_date(normalized["date"], timezone)
            transaction_type, amount = _parse_amount(normalized["amount"])
        except (ValueError, InvalidOperation, KeyError):
            raise HTTPException(status_code=422, detail=f"Linha {line}: data ou valor inválido.") from None
        external_id = normalized.get("external_id") or None
        if external_id and len(external_id) > 120:
            raise HTTPException(status_code=422, detail=f"Linha {line}: identificador externo muito longo.")
        fingerprint = _fingerprint(account.id, external_id, occurred_at, description, transaction_type, amount)
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        parsed_rows.append({
            "occurred_at": occurred_at,
            "description": description,
            "transaction_type": transaction_type,
            "amount": amount,
            "external_id": external_id,
            "fingerprint": fingerprint,
        })

    normalized_file_name = file_name.strip()
    if not normalized_file_name:
        raise HTTPException(status_code=422, detail="Informe o nome do arquivo.")
    statement_import = BankStatementImport(
        user_id=user.id,
        account_id=account.id,
        file_name=normalized_file_name[:180],
        file_sha256=digest,
        row_count=len(rows),
    )
    session.add(statement_import)
    await session.flush()
    created = 0
    skipped = 0
    for item in parsed_rows:
        duplicate = await session.scalar(
            select(BankStatementEntry.id).where(
                BankStatementEntry.user_id == user.id,
                BankStatementEntry.account_id == account.id,
                BankStatementEntry.fingerprint == item["fingerprint"],
            )
        )
        if duplicate is not None:
            skipped += 1
            continue
        session.add(BankStatementEntry(
            user_id=user.id,
            import_id=statement_import.id,
            account_id=account.id,
            **item,
        ))
        created += 1
    skipped += len(rows) - len(parsed_rows)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Este extrato foi importado em paralelo. Atualize a lista.") from None
    await session.refresh(statement_import)
    return StatementImportResponse(
        import_id=statement_import.id,
        rows_processed=len(rows),
        created=created,
        skipped=skipped,
    )


@router.get("/imports", response_model=list[StatementImportItem])
async def list_statement_imports(
    account_id: uuid.UUID | None = None,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[StatementImportItem]:
    query = select(BankStatementImport).where(BankStatementImport.user_id == user.id)
    if account_id is not None:
        query = query.where(BankStatementImport.account_id == account_id)
    rows = await session.scalars(query.order_by(BankStatementImport.created_at.desc()).limit(100))
    return [StatementImportItem.model_validate(row) for row in rows.all()]


@router.get("/entries", response_model=list[StatementEntryResponse])
async def list_statement_entries(
    account_id: uuid.UUID | None = None,
    entry_status: str = Query(default="unmatched", alias="status", pattern="^(unmatched|matched|ignored|all)$"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[StatementEntryResponse]:
    query = select(BankStatementEntry).where(BankStatementEntry.user_id == user.id)
    if account_id is not None:
        query = query.where(BankStatementEntry.account_id == account_id)
    if entry_status != "all":
        query = query.where(BankStatementEntry.status == entry_status)
    rows = await session.scalars(
        query.order_by(BankStatementEntry.occurred_at.desc(), BankStatementEntry.id)
        .limit(limit).offset(offset)
    )
    return [StatementEntryResponse.model_validate(row) for row in rows.all()]


@router.get("/entries/{entry_id}/candidates", response_model=list[MatchCandidate])
async def statement_match_candidates(
    entry_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[MatchCandidate]:
    entry = await session.scalar(select(BankStatementEntry).where(
        BankStatementEntry.id == entry_id, BankStatementEntry.user_id == user.id
    ))
    if entry is None:
        raise HTTPException(status_code=404, detail="Lançamento do extrato não encontrado.")
    reversed_ids = select(Transaction.reversal_of_transaction_id).where(
        Transaction.user_id == user.id,
        Transaction.reversal_of_transaction_id.is_not(None),
    )
    matched_ids = select(BankStatementEntry.matched_transaction_id).where(
        BankStatementEntry.user_id == user.id,
        BankStatementEntry.matched_transaction_id.is_not(None),
    )
    start = entry.occurred_at - timedelta(days=3)
    end = entry.occurred_at + timedelta(days=3)
    rows = await session.scalars(
        select(Transaction).where(
            Transaction.user_id == user.id,
            Transaction.account_id == entry.account_id,
            Transaction.transaction_type == entry.transaction_type,
            Transaction.amount == entry.amount,
            Transaction.occurred_at >= start,
            Transaction.occurred_at <= end,
            Transaction.transfer_id.is_(None),
            Transaction.reversal_of_transaction_id.is_(None),
            ~Transaction.id.in_(matched_ids),
            ~Transaction.id.in_(reversed_ids),
        ).order_by(Transaction.occurred_at.desc()).limit(20)
    )
    return [
        MatchCandidate(
            id=row.id,
            description=row.description,
            occurred_at=row.occurred_at,
            transaction_type=row.transaction_type,
            amount=row.amount,
        )
        for row in rows.all()
    ]


@router.post("/entries/{entry_id}/match", response_model=StatementEntryResponse)
async def match_statement_entry(
    entry_id: uuid.UUID,
    payload: MatchStatementEntry,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> StatementEntryResponse:
    entry = await session.scalar(
        select(BankStatementEntry).where(
            BankStatementEntry.id == entry_id, BankStatementEntry.user_id == user.id
        )
    )
    if entry is None:
        raise HTTPException(status_code=404, detail="Lançamento do extrato não encontrado.")
    transaction = await session.scalar(
        select(Transaction).where(
            Transaction.id == payload.transaction_id,
            Transaction.user_id == user.id,
        ).with_for_update()
    )
    if transaction is None:
        raise HTTPException(status_code=404, detail="Movimentação não encontrada.")
    entry = await session.scalar(
        select(BankStatementEntry).where(
            BankStatementEntry.id == entry_id, BankStatementEntry.user_id == user.id
        ).with_for_update()
    )
    if entry is None:
        raise HTTPException(status_code=404, detail="Lançamento do extrato não encontrado.")
    if entry.status != "unmatched":
        raise HTTPException(status_code=409, detail="Somente lançamentos não conciliados podem ser vinculados.")
    reversed_transaction = await session.scalar(
        select(Transaction.id).where(
            Transaction.user_id == user.id,
            Transaction.reversal_of_transaction_id == transaction.id,
        )
    )
    account_currency = await session.scalar(
        select(Account.currency).where(
            Account.id == entry.account_id, Account.user_id == user.id
        )
    )
    if (
        reversed_transaction is not None
        or transaction.account_id != entry.account_id
        or transaction.transaction_type != entry.transaction_type
        or transaction.amount != entry.amount
        or transaction.currency != account_currency
        or transaction.transfer_id is not None
        or transaction.reversal_of_transaction_id is not None
    ):
        raise HTTPException(
            status_code=422,
            detail="A movimentação não corresponde à conta, tipo ou valor do extrato.",
        )
    already_matched = await session.scalar(
        select(BankStatementEntry.id).where(
            BankStatementEntry.user_id == user.id,
            BankStatementEntry.matched_transaction_id == transaction.id,
        )
    )
    if already_matched is not None:
        raise HTTPException(status_code=409, detail="Esta movimentação já foi conciliada.")
    entry.status = "matched"
    entry.matched_transaction_id = transaction.id
    entry.matched_at = datetime.now(UTC)
    await session.commit()
    await session.refresh(entry)
    return StatementEntryResponse.model_validate(entry)


@router.post("/entries/{entry_id}/unmatch", response_model=StatementEntryResponse)
async def unmatch_statement_entry(
    entry_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> StatementEntryResponse:
    entry = await session.scalar(
        select(BankStatementEntry).where(
            BankStatementEntry.id == entry_id, BankStatementEntry.user_id == user.id
        ).with_for_update()
    )
    if entry is None:
        raise HTTPException(status_code=404, detail="Lançamento do extrato não encontrado.")
    if entry.status != "matched":
        raise HTTPException(status_code=409, detail="O lançamento não está conciliado.")
    entry.status = "unmatched"
    entry.matched_transaction_id = None
    entry.matched_at = None
    await session.commit()
    await session.refresh(entry)
    return StatementEntryResponse.model_validate(entry)


@router.post("/entries/{entry_id}/ignore", response_model=StatementEntryResponse)
async def ignore_statement_entry(
    entry_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> StatementEntryResponse:
    entry = await session.scalar(
        select(BankStatementEntry).where(
            BankStatementEntry.id == entry_id, BankStatementEntry.user_id == user.id
        ).with_for_update()
    )
    if entry is None:
        raise HTTPException(status_code=404, detail="Lançamento do extrato não encontrado.")
    if entry.status != "unmatched":
        raise HTTPException(status_code=409, detail="Somente lançamentos não conciliados podem ser ignorados.")
    entry.status = "ignored"
    await session.commit()
    await session.refresh(entry)
    return StatementEntryResponse.model_validate(entry)


@router.get("/summary", response_model=list[ReconciliationSummary])
async def reconciliation_summary(
    account_id: uuid.UUID | None = None,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[ReconciliationSummary]:
    query = select(
        BankStatementEntry.account_id,
        func.count(BankStatementEntry.id),
        func.sum(case((BankStatementEntry.status == "matched", 1), else_=0)),
        func.sum(case((BankStatementEntry.status == "unmatched", 1), else_=0)),
        func.sum(case((BankStatementEntry.status == "ignored", 1), else_=0)),
        func.coalesce(
            func.sum(
                case(
                    (
                        (BankStatementEntry.status == "unmatched")
                        & (BankStatementEntry.transaction_type == "income"),
                        BankStatementEntry.amount,
                    ),
                    else_=0,
                )
            ),
            0,
        ),
        func.coalesce(
            func.sum(
                case(
                    (
                        (BankStatementEntry.status == "unmatched")
                        & (BankStatementEntry.transaction_type == "expense"),
                        BankStatementEntry.amount,
                    ),
                    else_=0,
                )
            ),
            0,
        ),
    ).where(BankStatementEntry.user_id == user.id)
    if account_id is not None:
        query = query.where(BankStatementEntry.account_id == account_id)
    rows = await session.execute(query.group_by(BankStatementEntry.account_id))
    results = []
    for account, total, matched, unmatched, ignored, income, expense in rows:
        results.append(ReconciliationSummary(
            account_id=account,
            total_entries=total,
            matched=matched or 0,
            unmatched=unmatched or 0,
            ignored=ignored or 0,
            unmatched_income=income or Decimal("0.00"),
            unmatched_expense=expense or Decimal("0.00"),
        ))
    return results
