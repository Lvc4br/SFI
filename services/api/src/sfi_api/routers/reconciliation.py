import csv
import hashlib
import io
import posixpath
import re
import uuid
import zipfile
from datetime import UTC, date, datetime, time, timedelta
from datetime import timezone as dt_timezone
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from defusedxml.common import DefusedXmlException
from defusedxml import ElementTree as SafeET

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


def _parse_ofx_date(raw: str, local_timezone: ZoneInfo) -> datetime:
    value = raw.strip()
    match = re.fullmatch(
        r"(\d{8})(\d{6})?(?:\.\d+)?(?:\[([+-]?)(\d{1,2})(?::(\d{2}))?(?::[^\]]*)?\])?",
        value,
    )
    if match is None:
        raise ValueError("Data OFX inválida.")
    day, clock, offset_sign, offset_hours, offset_minutes = match.groups()
    parsed = datetime.strptime(day + (clock or "120000"), "%Y%m%d%H%M%S")
    if offset_hours is None:
        parsed = parsed.replace(tzinfo=local_timezone)
    else:
        hours = int(offset_hours)
        minutes = int(offset_minutes or "0")
        if abs(hours) > 14 or minutes > 59 or (abs(hours) == 14 and minutes != 0):
            raise ValueError("Fuso horário OFX fora do intervalo permitido.")
        total_minutes = (hours * 60 + minutes) * (-1 if offset_sign == "-" else 1)
        parsed = parsed.replace(tzinfo=dt_timezone(timedelta(minutes=total_minutes)))
    return parsed.astimezone(UTC)


def _parse_ofx_transactions(content: str) -> list[dict[str, str]]:
    """Parse OFX SGML/XML transaction blocks using a bounded linear scan."""
    rows: list[dict[str, str]] = []
    current: dict[str, str] | None = None
    cursor = 0
    while True:
        tag_start = content.find("<", cursor)
        if tag_start < 0:
            break
        tag_end = content.find(">", tag_start + 1)
        if tag_end < 0:
            raise ValueError("Tag OFX incompleta.")
        raw_tag = content[tag_start + 1 : tag_end].strip()
        tag = raw_tag.upper()
        next_tag = content.find("<", tag_end + 1)

        if tag == "STMTTRN":
            if current is not None:
                raise ValueError("Bloco STMTTRN aninhado ou não finalizado.")
            current = {}
        elif tag == "/STMTTRN":
            if current is None:
                raise ValueError("Bloco STMTTRN sem abertura.")
            rows.append(current)
            current = None
        elif tag == "/BANKTRANLIST":
            if current is not None:
                raise ValueError("Bloco STMTTRN não finalizado.")
            break
        elif current is not None and tag.isalnum():
            value_end = next_tag if next_tag >= 0 else len(content)
            value = content[tag_end + 1 : value_end].strip()
            if value:
                current[tag.lower()] = value

        if len(rows) > 5000:
            raise HTTPException(status_code=413, detail="O extrato OFX excede 5.000 movimentações.")
        if next_tag < 0:
            break
        cursor = next_tag

    if current is not None:
        raise ValueError("O último bloco STMTTRN não foi finalizado.")
    if not rows:
        raise ValueError("O arquivo OFX não contém movimentações STMTTRN.")
    if len(rows) > 5000:
        raise HTTPException(status_code=413, detail="O extrato OFX excede 5.000 movimentações.")
    return rows


@router.post(
    "/imports/ofx",
    response_model=StatementImportResponse,
    status_code=status.HTTP_201_CREATED,
)
async def import_statement_ofx(
    request: Request,
    response: Response,
    account_id: uuid.UUID,
    file_name: str = Query(default="extrato.ofx", min_length=1, max_length=180),
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> StatementImportResponse:
    chunks: list[bytes] = []
    total_size = 0
    async for chunk in request.stream():
        total_size += len(chunk)
        if total_size > 2_097_152:
            raise HTTPException(status_code=413, detail="O extrato OFX deve ter até 2 MiB.")
        chunks.append(chunk)
    raw = b"".join(chunks)
    if not raw:
        raise HTTPException(status_code=413, detail="O extrato OFX deve ter até 2 MiB.")
    try:
        content = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(status_code=422, detail="O OFX precisa estar em UTF-8.") from None
    if "<OFX" not in content.upper() or "<STMTTRN" not in content.upper():
        raise HTTPException(status_code=422, detail="Estrutura OFX não reconhecida.")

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

    timezone_name = request.headers.get("X-Timezone", "UTC")
    try:
        local_timezone = ZoneInfo(timezone_name)
    except Exception:
        raise HTTPException(status_code=422, detail="Fuso horário inválido.") from None
    try:
        rows = _parse_ofx_transactions(content)
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None

    parsed_rows: list[dict] = []
    seen: set[str] = set()
    for line, row in enumerate(rows, start=1):
        amount_text = row.get("trnamt", "").strip()
        description = (row.get("name") or row.get("memo") or "").strip()
        external_id = row.get("fitid", "").strip() or None
        try:
            amount = Decimal(amount_text)
            if not amount.is_finite() or amount == 0 or amount.as_tuple().exponent < -2:
                raise ValueError("Valor OFX inválido.")
            amount = abs(amount)
            if amount > Decimal("9999999999999999.99"):
                raise ValueError("Valor OFX excede o limite financeiro.")
            occurred_at = _parse_ofx_date(row.get("dtposted", ""), local_timezone)
        except (InvalidOperation, ValueError):
            raise HTTPException(
                status_code=422,
                detail=f"Movimentação OFX {line}: data ou valor inválido.",
            ) from None
        if not description or len(description) > 180:
            raise HTTPException(
                status_code=422,
                detail=f"Movimentação OFX {line}: descrição ausente ou inválida.",
            )
        if external_id and len(external_id) > 120:
            raise HTTPException(
                status_code=422,
                detail=f"Movimentação OFX {line}: FITID excede 120 caracteres.",
            )
        transaction_type = "expense" if Decimal(amount_text) < 0 else "income"
        fingerprint = _fingerprint(
            account.id, external_id, occurred_at, description, transaction_type, amount
        )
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
        raise HTTPException(
            status_code=409,
            detail="Este extrato foi importado em paralelo. Atualize a lista.",
        ) from None
    await session.refresh(statement_import)
    return StatementImportResponse(
        import_id=statement_import.id,
        rows_processed=len(rows),
        created=created,
        skipped=skipped,
    )


_XLSX_NS = {
    "main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "rel": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "pkg": "http://schemas.openxmlformats.org/package/2006/relationships",
}


def _xlsx_member_name(name: str) -> str:
    normalized = posixpath.normpath(name.lstrip("/"))
    if normalized in {"", "."} or normalized == ".." or normalized.startswith("../"):
        raise ValueError("Caminho interno XLSX inválido.")
    return normalized


def _read_xlsx_rows(raw: bytes) -> list[dict[str, str]]:
    """Read the first worksheet from a bounded, non-encrypted XLSX archive."""
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            infos = archive.infolist()
            if not infos or len(infos) > 128:
                raise ValueError("O XLSX excede o limite de arquivos internos.")
            total_uncompressed = 0
            members: dict[str, zipfile.ZipInfo] = {}
            for info in infos:
                name = _xlsx_member_name(info.filename)
                if name in members or info.flag_bits & 0x1:
                    raise ValueError("Arquivo XLSX duplicado ou criptografado.")
                if info.file_size > 8 * 1024 * 1024:
                    raise ValueError("Um componente interno XLSX excede 8 MiB.")
                total_uncompressed += info.file_size
                if total_uncompressed > 16 * 1024 * 1024:
                    raise ValueError("O conteúdo descompactado XLSX excede 16 MiB.")
                if info.file_size and (
                    info.compress_size == 0 or info.file_size / info.compress_size > 100
                ):
                    raise ValueError("Taxa de compactação XLSX suspeita.")
                members[name] = info

            def read_xml(name: str):
                member = members.get(name)
                if member is None:
                    raise ValueError(f"Componente XLSX ausente: {name}.")
                return SafeET.fromstring(archive.read(member))

            workbook = read_xml("xl/workbook.xml")
            relationships = read_xml("xl/_rels/workbook.xml.rels")
            first_sheet = workbook.find("main:sheets/main:sheet", _XLSX_NS)
            if first_sheet is None:
                raise ValueError("A planilha XLSX não contém abas.")
            relationship_id = first_sheet.attrib.get(f"{{{_XLSX_NS['rel']}}}id")
            relation = next(
                (
                    item for item in relationships.findall("pkg:Relationship", _XLSX_NS)
                    if item.attrib.get("Id") == relationship_id
                ),
                None,
            )
            if relation is None or relation.attrib.get("TargetMode") == "External":
                raise ValueError("Referência da primeira aba XLSX inválida.")
            target = relation.attrib.get("Target", "")
            worksheet_path = _xlsx_member_name(
                target.lstrip("/") if target.startswith("/") else posixpath.join("xl", target)
            )
            if not worksheet_path.startswith("xl/worksheets/"):
                raise ValueError("A primeira aba XLSX aponta para um caminho inválido.")

            shared_strings: list[str] = []
            if "xl/sharedStrings.xml" in members:
                shared_root = read_xml("xl/sharedStrings.xml")
                for item in shared_root.findall("main:si", _XLSX_NS):
                    shared_strings.append("".join(node.text or "" for node in item.iter() if node.tag.endswith("}t")))

            sheet = read_xml(worksheet_path)
            rows: list[dict[str, str]] = []
            for row_node in sheet.findall(".//main:sheetData/main:row", _XLSX_NS):
                cells: dict[int, str] = {}
                for cell in row_node.findall("main:c", _XLSX_NS):
                    reference = cell.attrib.get("r", "")
                    letters = "".join(char for char in reference if char.isalpha()).upper()
                    if not letters:
                        raise ValueError("Referência de célula XLSX inválida.")
                    column = 0
                    for char in letters:
                        column = column * 26 + ord(char) - 64
                    value_node = cell.find("main:v", _XLSX_NS)
                    cell_type = cell.attrib.get("t")
                    if cell_type == "inlineStr":
                        value = "".join(node.text or "" for node in cell.findall(".//main:t", _XLSX_NS))
                    elif value_node is None or value_node.text is None:
                        value = ""
                    elif cell_type == "s":
                        try:
                            value = shared_strings[int(value_node.text)]
                        except (ValueError, IndexError):
                            raise ValueError("Índice de texto compartilhado XLSX inválido.") from None
                    else:
                        value = value_node.text
                    cells[column] = value
                if cells:
                    rows.append({str(index): value for index, value in cells.items()})
                if len(rows) > 5001:
                    raise ValueError("O XLSX excede 5.000 linhas de dados.")
            if len(rows) < 2:
                raise ValueError("A planilha XLSX precisa conter cabeçalho e ao menos uma linha.")
            header_pairs = [
                (int(index), value.strip().lower())
                for index, value in sorted(rows[0].items(), key=lambda item: int(item[0]))
            ]
            header_values = [name for _, name in header_pairs]
            if any(not value for value in header_values) or len(set(header_values)) != len(header_values):
                raise ValueError("Cabeçalhos XLSX vazios ou duplicados.")
            headers = {name: index for index, name in header_pairs}
            if not {"date", "description", "amount"}.issubset(headers):
                raise ValueError("O XLSX precisa conter as colunas date, description e amount.")
            normalized_rows: list[dict[str, str]] = []
            for row_number, row in enumerate(rows[1:], start=2):
                normalized = {name: row.get(str(index), "").strip() for name, index in headers.items()}
                if any(value is None for value in normalized.values()):
                    raise ValueError(f"Linha {row_number}: célula inválida.")
                normalized_rows.append(normalized)
            if len(normalized_rows) > 5000:
                raise ValueError("O XLSX excede 5.000 linhas de dados.")
            return normalized_rows
    except zipfile.BadZipFile:
        raise ValueError("O arquivo não é um XLSX válido.") from None
    except (DefusedXmlException, KeyError, OSError, RuntimeError, SafeET.ParseError):
        raise ValueError("Não foi possível interpretar a estrutura XLSX.") from None


def _parse_xlsx_date(raw: str, timezone: ZoneInfo) -> datetime:
    value = raw.strip()
    try:
        serial = Decimal(value)
        if serial.is_finite() and serial >= 0:
            whole_days = int(serial)
            fractional = serial - whole_days
            microseconds = int(fractional * Decimal(86_400_000_000))
            parsed = datetime(1899, 12, 30) + timedelta(days=whole_days, microseconds=microseconds)
            return parsed.replace(tzinfo=timezone).astimezone(UTC)
    except (InvalidOperation, OverflowError, ValueError):
        pass
    return _parse_statement_date(value, timezone)


@router.post(
    "/imports/xlsx",
    response_model=StatementImportResponse,
    status_code=status.HTTP_201_CREATED,
)
async def import_statement_xlsx(
    request: Request,
    response: Response,
    account_id: uuid.UUID,
    file_name: str = Query(default="extrato.xlsx", min_length=1, max_length=180),
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> StatementImportResponse:
    chunks: list[bytes] = []
    total_size = 0
    async for chunk in request.stream():
        total_size += len(chunk)
        if total_size > 2_097_152:
            raise HTTPException(status_code=413, detail="O extrato XLSX deve ter até 2 MiB.")
        chunks.append(chunk)
    raw = b"".join(chunks)
    if not raw:
        raise HTTPException(status_code=413, detail="O extrato XLSX deve ter até 2 MiB.")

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

    timezone_name = request.headers.get("X-Timezone", "UTC")
    try:
        timezone = ZoneInfo(timezone_name)
    except Exception:
        raise HTTPException(status_code=422, detail="Fuso horário inválido.") from None
    try:
        rows = _read_xlsx_rows(raw)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None

    parsed_rows: list[dict] = []
    seen: set[str] = set()
    for line, row in enumerate(rows, start=2):
        description = row.get("description", "").strip()
        if not description or len(description) > 180:
            raise HTTPException(status_code=422, detail=f"Linha {line}: descrição inválida.")
        try:
            occurred_at = _parse_xlsx_date(row.get("date", ""), timezone)
            transaction_type, amount = _parse_amount(row.get("amount", ""))
        except (ValueError, InvalidOperation):
            raise HTTPException(status_code=422, detail=f"Linha {line}: data ou valor inválido.") from None
        external_id = row.get("external_id") or None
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
