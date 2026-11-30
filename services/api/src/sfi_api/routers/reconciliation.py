# ruff: noqa: E501
import csv
import hashlib
import io
import uuid
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from sfi_api.database import get_session
from sfi_api.dependencies import get_current_user
from sfi_api.models.finance import Account, Transaction
from sfi_api.models.reconciliation import AccountReconciliation, ReconciliationItem
from sfi_api.models.user import User
from sfi_api.schemas.reconciliation import (
    ReconciliationItemResponse,
    ReconciliationCandidateResponse,
    ReconciliationMatchCreate,
    ReconciliationResponse,
    ReconciliationSummaryResponse,
)

router = APIRouter(prefix="/finance", tags=["reconciliation"])


def _parse_statement_csv(content: bytes) -> list[dict]:
    if not content or len(content) > 1024 * 1024:
        raise ValueError("O CSV deve ter conteúdo e no máximo 1 MiB.")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("O CSV precisa usar UTF-8.") from exc
    first_line = text.splitlines()[0] if text.splitlines() else ""
    delimiter = ";" if first_line.count(";") > first_line.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    if reader.fieldnames is None:
        raise ValueError("CSV sem cabeçalho.")
    normalized_headers = {name.strip().lower() for name in reader.fieldnames if name}
    required = {"date", "description", "amount", "type"}
    if not required.issubset(normalized_headers):
        raise ValueError("Use as colunas obrigatórias: date, description, amount, type; reference é opcional.")
    rows = []
    for line_number, row in enumerate(reader, start=2):
        if line_number > 1001:
            raise ValueError("O CSV pode conter no máximo 1000 lançamentos.")
        values = {key.strip().lower(): (value or "").strip() for key, value in row.items() if key}
        date_value = values.get("date", "")
        try:
            try:
                parsed_date = date.fromisoformat(date_value)
            except ValueError:
                parsed_date = datetime.strptime(date_value, "%d/%m/%Y").date()
            amount_text = values.get("amount", "")
            if "," in amount_text and "." in amount_text:
                if amount_text.rfind(",") > amount_text.rfind("."):
                    amount_text = amount_text.replace(".", "").replace(",", ".")
                else:
                    amount_text = amount_text.replace(",", "")
            elif "," in amount_text:
                amount_text = amount_text.replace(",", ".")
            amount = Decimal(amount_text).quantize(Decimal("0.01"))
        except (ValueError, InvalidOperation) as exc:
            raise ValueError(f"Data ou valor inválido na linha {line_number}.") from exc
        if not amount.is_finite() or amount <= 0:
            raise ValueError(f"O valor deve ser positivo na linha {line_number}.")
        transaction_type = values.get("type", "").casefold()
        if transaction_type in {"income", "credit", "entrada"}:
            transaction_type = "income"
        elif transaction_type in {"expense", "debit", "saida", "saída"}:
            transaction_type = "expense"
        else:
            raise ValueError(f"Tipo inválido na linha {line_number}; use income ou expense.")
        description = values.get("description", "")
        if not description:
            raise ValueError(f"Descrição ausente na linha {line_number}.")
        rows.append({
            "external_reference": values.get("reference") or None,
            "description": description[:180],
            "amount": amount,
            "transaction_type": transaction_type,
            "occurred_at": datetime.combine(parsed_date, time.min, tzinfo=UTC),
        })
    if not rows:
        raise ValueError("O CSV não contém lançamentos.")
    return rows


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


async def _reconciliation_response(
    session: AsyncSession,
    reconciliation: AccountReconciliation,
    user_id: uuid.UUID,
) -> ReconciliationResponse:
    items = await session.scalars(
        select(ReconciliationItem)
        .where(
            ReconciliationItem.reconciliation_id == reconciliation.id,
            ReconciliationItem.user_id == user_id,
        )
        .order_by(ReconciliationItem.occurred_at, ReconciliationItem.id)
    )
    return ReconciliationResponse(
        id=reconciliation.id,
        account_id=reconciliation.account_id,
        period_start=reconciliation.period_start,
        period_end=reconciliation.period_end,
        opening_balance=reconciliation.opening_balance,
        closing_balance=reconciliation.closing_balance,
        currency=reconciliation.currency,
        status=reconciliation.status,
        created_at=reconciliation.created_at,
        completed_at=reconciliation.completed_at,
        items=[ReconciliationItemResponse.model_validate(item) for item in items.all()],
    )


@router.post(
    "/accounts/{account_id}/reconciliations/import-csv",
    response_model=ReconciliationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def import_statement_csv(
    account_id: uuid.UUID,
    request: Request,
    response: Response,
    period_start: date = Query(),
    period_end: date = Query(),
    opening_balance: Decimal = Query(),
    closing_balance: Decimal = Query(),
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> ReconciliationResponse:
    if period_end < period_start:
        raise HTTPException(status_code=422, detail="O fim do período deve ser posterior ao início.")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 1024 * 1024:
            raise HTTPException(status_code=413, detail="O CSV deve ter no máximo 1 MiB.")
    content = bytes(body)
    try:
        parsed_rows = _parse_statement_csv(content)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if any(not period_start <= row["occurred_at"].date() <= period_end for row in parsed_rows):
        raise HTTPException(status_code=422, detail="Há lançamentos do CSV fora do período informado.")
    source_hash = hashlib.sha256(content).hexdigest()
    existing = await session.scalar(
        select(AccountReconciliation).where(
            AccountReconciliation.user_id == user.id,
            AccountReconciliation.account_id == account_id,
            AccountReconciliation.source_hash == source_hash,
        )
    )
    if existing is not None:
        if (
            existing.period_start != period_start
            or existing.period_end != period_end
            or existing.opening_balance != opening_balance
            or existing.closing_balance != closing_balance
        ):
            raise HTTPException(status_code=409, detail="O mesmo extrato já foi importado com outros parâmetros.")
        response.status_code = status.HTTP_200_OK
        return await _reconciliation_response(session, existing, user.id)

    account = await session.scalar(
        select(Account).where(Account.id == account_id, Account.user_id == user.id)
    )
    if account is None:
        raise HTTPException(status_code=404, detail="Conta não encontrada.")
    candidates_result = await session.scalars(
        select(Transaction).where(
            Transaction.user_id == user.id,
            Transaction.account_id == account_id,
            Transaction.occurred_at >= datetime.combine(period_start, time.min, tzinfo=UTC) - timedelta(days=1),
            Transaction.occurred_at <= datetime.combine(period_end, time.max, tzinfo=UTC) + timedelta(days=1),
        )
    )
    candidates = list(candidates_result.all())
    reconciliation = AccountReconciliation(
        user_id=user.id,
        account_id=account.id,
        period_start=period_start,
        period_end=period_end,
        opening_balance=opening_balance,
        closing_balance=closing_balance,
        currency=account.currency,
        source_hash=source_hash,
        status="draft",
    )
    session.add(reconciliation)
    await session.flush()
    used_suggestions = set()
    for row in parsed_rows:
        matches = [
            transaction for transaction in candidates
            if transaction.id not in used_suggestions
            and transaction.transaction_type == row["transaction_type"]
            and transaction.amount == row["amount"]
            and abs((_utc(transaction.occurred_at).date() - row["occurred_at"].date()).days) <= 1
        ]
        suggested_id = matches[0].id if len(matches) == 1 else None
        if suggested_id is not None:
            used_suggestions.add(suggested_id)
        session.add(
            ReconciliationItem(
                user_id=user.id,
                reconciliation_id=reconciliation.id,
                transaction_id=None,
                suggested_transaction_id=suggested_id,
                external_reference=row["external_reference"],
                description=row["description"],
                amount=row["amount"],
                transaction_type=row["transaction_type"],
                occurred_at=row["occurred_at"],
                status="unmatched",
            )
        )
    try:
        await session.commit()
        await session.refresh(reconciliation)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Extrato duplicado ou conflito de importação.") from None
    return await _reconciliation_response(session, reconciliation, user.id)


@router.get("/reconciliations", response_model=list[ReconciliationResponse])
async def list_reconciliations(
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[ReconciliationResponse]:
    rows = await session.scalars(
        select(AccountReconciliation)
        .where(AccountReconciliation.user_id == user.id)
        .order_by(AccountReconciliation.created_at.desc())
    )
    return [
        await _reconciliation_response(session, item, user.id)
        for item in rows.all()
    ]


@router.get(
    "/reconciliations/{reconciliation_id}/items/{item_id}/candidates",
    response_model=list[ReconciliationCandidateResponse],
)
async def list_reconciliation_candidates(
    reconciliation_id: uuid.UUID,
    item_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[ReconciliationCandidateResponse]:
    reconciliation = await session.scalar(
        select(AccountReconciliation).where(
            AccountReconciliation.id == reconciliation_id,
            AccountReconciliation.user_id == user.id,
        )
    )
    if reconciliation is None:
        raise HTTPException(status_code=404, detail="Conciliação não encontrada.")
    item = await session.scalar(
        select(ReconciliationItem).where(
            ReconciliationItem.id == item_id,
            ReconciliationItem.reconciliation_id == reconciliation_id,
            ReconciliationItem.user_id == user.id,
        )
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Lançamento do extrato não encontrado.")
    if item.status == "matched":
        return []
    start = _utc(item.occurred_at) - timedelta(days=7)
    end = _utc(item.occurred_at) + timedelta(days=7)
    matched_ids = select(ReconciliationItem.transaction_id).where(
        ReconciliationItem.reconciliation_id == reconciliation_id,
        ReconciliationItem.user_id == user.id,
        ReconciliationItem.transaction_id.is_not(None),
    )
    candidates = await session.scalars(
        select(Transaction).where(
            Transaction.user_id == user.id,
            Transaction.account_id == reconciliation.account_id,
            Transaction.transaction_type == item.transaction_type,
            Transaction.amount == item.amount,
            Transaction.occurred_at >= start,
            Transaction.occurred_at <= end,
            ~Transaction.id.in_(matched_ids),
        ).order_by(Transaction.occurred_at.desc())
    )
    return [
        ReconciliationCandidateResponse(
            id=transaction.id,
            description=transaction.description,
            amount=transaction.amount,
            transaction_type=transaction.transaction_type,
            occurred_at=transaction.occurred_at,
        )
        for transaction in candidates.all()
    ]


@router.post(
    "/reconciliations/{reconciliation_id}/items/{item_id}/match",
    response_model=ReconciliationItemResponse,
)
async def match_reconciliation_item(
    reconciliation_id: uuid.UUID,
    item_id: uuid.UUID,
    payload: ReconciliationMatchCreate,
    response: Response,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> ReconciliationItemResponse:
    reconciliation = await session.scalar(
        select(AccountReconciliation).where(
            AccountReconciliation.id == reconciliation_id,
            AccountReconciliation.user_id == user.id,
        ).with_for_update()
    )
    if reconciliation is None:
        raise HTTPException(status_code=404, detail="Conciliação não encontrada.")
    if reconciliation.status != "draft":
        raise HTTPException(status_code=409, detail="A conciliação já foi concluída.")
    item = await session.scalar(
        select(ReconciliationItem).where(
            ReconciliationItem.id == item_id,
            ReconciliationItem.reconciliation_id == reconciliation_id,
            ReconciliationItem.user_id == user.id,
        ).with_for_update()
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Lançamento do extrato não encontrado.")
    if item.status == "matched":
        if item.transaction_id == payload.transaction_id:
            response.status_code = status.HTTP_200_OK
            return ReconciliationItemResponse.model_validate(item)
        raise HTTPException(status_code=409, detail="Este lançamento já foi conciliado.")
    transaction = await session.scalar(
        select(Transaction).where(
            Transaction.id == payload.transaction_id,
            Transaction.user_id == user.id,
            Transaction.account_id == reconciliation.account_id,
        )
    )
    if transaction is None:
        raise HTTPException(status_code=404, detail="Lançamento financeiro não encontrado nesta conta.")
    if transaction.transaction_type != item.transaction_type or transaction.amount != item.amount:
        raise HTTPException(status_code=422, detail="Tipo ou valor do lançamento não corresponde ao extrato.")
    if abs((_utc(transaction.occurred_at).date() - item.occurred_at.date()).days) > 7:
        raise HTTPException(status_code=422, detail="A data do lançamento não corresponde ao extrato.")
    already_used = await session.scalar(
        select(ReconciliationItem.id).where(
            ReconciliationItem.reconciliation_id == reconciliation_id,
            ReconciliationItem.user_id == user.id,
            ReconciliationItem.transaction_id == transaction.id,
        )
    )
    if already_used is not None:
        raise HTTPException(status_code=409, detail="Este lançamento financeiro já está conciliado.")
    item.transaction_id = transaction.id
    item.status = "matched"
    item.matched_at = datetime.now(UTC)
    await session.commit()
    await session.refresh(item)
    return ReconciliationItemResponse.model_validate(item)


@router.post(
    "/reconciliations/{reconciliation_id}/complete",
    response_model=ReconciliationSummaryResponse,
)
async def complete_reconciliation(
    reconciliation_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> ReconciliationSummaryResponse:
    reconciliation = await session.scalar(
        select(AccountReconciliation).where(
            AccountReconciliation.id == reconciliation_id,
            AccountReconciliation.user_id == user.id,
        ).with_for_update()
    )
    if reconciliation is None:
        raise HTTPException(status_code=404, detail="Conciliação não encontrada.")
    if reconciliation.status == "completed":
        return await _reconciliation_summary(session, reconciliation, user.id)
    items_result = await session.scalars(
        select(ReconciliationItem).where(
            ReconciliationItem.reconciliation_id == reconciliation_id,
            ReconciliationItem.user_id == user.id,
        )
    )
    items = list(items_result.all())
    unmatched = [item for item in items if item.status != "matched"]
    if unmatched:
        raise HTTPException(status_code=409, detail="Existem lançamentos do extrato sem conciliação.")
    matched_ids = {item.transaction_id for item in items if item.transaction_id is not None}
    start = datetime.combine(reconciliation.period_start, time.min, tzinfo=UTC)
    end = datetime.combine(reconciliation.period_end, time.max, tzinfo=UTC)
    book_rows = await session.scalars(
        select(Transaction).where(
            Transaction.user_id == user.id,
            Transaction.account_id == reconciliation.account_id,
            or_(
                (Transaction.occurred_at >= start) & (Transaction.occurred_at <= end),
                Transaction.id.in_(matched_ids),
            ),
        )
    )
    book_transactions = list(book_rows.all())
    unmatched_book = [item for item in book_transactions if item.id not in matched_ids]
    if unmatched_book:
        raise HTTPException(status_code=409, detail="Existem lançamentos da conta que não constam no extrato.")
    net_movement = sum(
        (item.amount if item.transaction_type == "income" else -item.amount)
        for item in book_transactions
    )
    expected_closing = reconciliation.opening_balance + net_movement
    difference = expected_closing - reconciliation.closing_balance
    if abs(difference) > Decimal("0.01"):
        raise HTTPException(status_code=422, detail=f"Saldo final diverge em {difference}.")
    reconciliation.status = "completed"
    reconciliation.completed_at = datetime.now(UTC)
    await session.commit()
    await session.refresh(reconciliation)
    return await _reconciliation_summary(session, reconciliation, user.id)


async def _reconciliation_summary(
    session: AsyncSession,
    reconciliation: AccountReconciliation,
    user_id: uuid.UUID,
) -> ReconciliationSummaryResponse:
    items = await session.scalars(
        select(ReconciliationItem).where(
            ReconciliationItem.reconciliation_id == reconciliation.id,
            ReconciliationItem.user_id == user_id,
        )
    )
    values = list(items.all())
    matched_ids = {item.transaction_id for item in values if item.transaction_id is not None}
    start = datetime.combine(reconciliation.period_start, time.min, tzinfo=UTC)
    end = datetime.combine(reconciliation.period_end, time.max, tzinfo=UTC)
    book = await session.scalars(
        select(Transaction).where(
            Transaction.user_id == user_id,
            Transaction.account_id == reconciliation.account_id,
            or_(
                (Transaction.occurred_at >= start) & (Transaction.occurred_at <= end),
                Transaction.id.in_(matched_ids),
            ),
        )
    )
    book_values = list(book.all())
    net = sum(
        (item.amount if item.transaction_type == "income" else -item.amount)
        for item in book_values
    )
    difference = reconciliation.opening_balance + net - reconciliation.closing_balance
    return ReconciliationSummaryResponse(
        reconciliation_id=reconciliation.id,
        statement_items=len(values),
        matched_items=sum(item.status == "matched" for item in values),
        unmatched_items=sum(item.status != "matched" for item in values),
        unmatched_book_transactions=sum(item.id not in matched_ids for item in book_values),
        statement_difference=difference,
    )
