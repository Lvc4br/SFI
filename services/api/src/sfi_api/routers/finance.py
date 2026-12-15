import csv
import hashlib
import io
import json
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import ValidationError
from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from sfi_api.database import get_session
from sfi_api.dependencies import get_current_user
from sfi_api.models.bank_reconciliation import BankStatementEntry
from sfi_api.models.debt_goal_patrimony import Debt, DebtPayment
from sfi_api.models.finance import (
    Account,
    Budget,
    Category,
    CreditCardInvoice,
    CreditCardInvoicePayment,
    Transaction,
    Transfer,
)
from sfi_api.models.recurrence import Recurrence
from sfi_api.models.shopping import ShoppingListItem
from sfi_api.models.transfer_reversal import TransferReversal
from sfi_api.models.user import User
from sfi_api.schemas.finance import (
    AccountCreate,
    AccountResponse,
    AccountUpdate,
    BudgetCreate,
    BudgetResponse,
    BudgetUpdate,
    CategoryCreate,
    CategoryResponse,
    CategoryUpdate,
    TransactionCreate,
    TransactionCsvImportResponse,
    TransactionPageResponse,
    TransactionResponse,
    TransactionReversalResponse,
    TransferCreate,
    TransferResponse,
)
from sfi_api.schemas.transfer_reversal import TransferReversalResponse
from sfi_api.timezone import get_request_timezone

router = APIRouter(prefix="/finance", tags=["finance"])

def _same_instant(left: datetime, right: datetime) -> bool:
    if left.tzinfo is None or left.utcoffset() is None:
        left = left.replace(tzinfo=UTC)
    if right.tzinfo is None or right.utcoffset() is None:
        right = right.replace(tzinfo=UTC)
    return left.astimezone(UTC) == right.astimezone(UTC)





def _transfer_matches_payload(transfer: Transfer, payload: TransferCreate) -> bool:
    same_fields = (
        transfer.source_account_id == payload.source_account_id
        and transfer.destination_account_id == payload.destination_account_id
        and transfer.amount == payload.amount
        and transfer.description == payload.description
    )
    if not same_fields:
        return False
    return (
        "occurred_at" not in payload.model_fields_set
        or _same_instant(transfer.occurred_at, payload.occurred_at)
    )


def _transaction_matches_payload(
    transaction: Transaction, payload: TransactionCreate, currency: str
) -> bool:
    same_fields = (
        transaction.account_id == payload.account_id
        and transaction.category_id == payload.category_id
        and transaction.transaction_type == payload.transaction_type
        and transaction.amount == payload.amount
        and transaction.currency == currency
        and transaction.description == payload.description
    )
    if not same_fields:
        return False
    return (
        "occurred_at" not in payload.model_fields_set
        or _same_instant(transaction.occurred_at, payload.occurred_at)
    )



@router.post("/accounts", response_model=AccountResponse, status_code=status.HTTP_201_CREATED)
async def create_account(
    payload: AccountCreate,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> AccountResponse:
    account = Account(user_id=user.id, **payload.model_dump())
    session.add(account)
    await session.commit()
    await session.refresh(account)
    return AccountResponse.model_validate(account)


@router.get("/accounts", response_model=list[AccountResponse])
async def list_accounts(
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[AccountResponse]:
    result = await session.scalars(
        select(Account).where(Account.user_id == user.id).order_by(Account.created_at.desc())
    )
    return [AccountResponse.model_validate(item) for item in result.all()]


@router.patch("/accounts/{account_id}", response_model=AccountResponse)
async def update_account(
    account_id: uuid.UUID,
    payload: AccountUpdate,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> AccountResponse:
    account = await session.scalar(
        select(Account).where(Account.id == account_id, Account.user_id == user.id)
    )
    if account is None:
        raise HTTPException(status_code=404, detail="Conta não encontrada.")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(account, key, value)
    await session.commit()
    await session.refresh(account)
    return AccountResponse.model_validate(account)


@router.delete("/accounts/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(
    account_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> None:
    account = await session.scalar(
        select(Account).where(Account.id == account_id, Account.user_id == user.id)
    )
    if account is None:
        raise HTTPException(status_code=404, detail="Conta não encontrada.")
    transaction_count = await session.scalar(
        select(func.count(Transaction.id)).where(
            Transaction.user_id == user.id, Transaction.account_id == account_id
        )
    )
    transfer_count = await session.scalar(
        select(func.count(Transfer.id)).where(
            Transfer.user_id == user.id,
            (Transfer.source_account_id == account_id)
            | (Transfer.destination_account_id == account_id),
        )
    )
    recurrence_count = await session.scalar(
        select(func.count(Recurrence.id)).where(
            Recurrence.user_id == user.id, Recurrence.account_id == account_id
        )
    )
    if (
        account.opening_balance != Decimal('0.00')
        or transaction_count
        or transfer_count
        or recurrence_count
    ):
        raise HTTPException(
            status_code=409,
            detail="Esta conta já possui histórico financeiro e não pode ser excluída.",
        )
    await session.delete(account)
    await session.commit()


@router.post("/categories", response_model=CategoryResponse, status_code=status.HTTP_201_CREATED)
async def create_category(
    payload: CategoryCreate,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> CategoryResponse:
    category = Category(user_id=user.id, **payload.model_dump())
    session.add(category)
    try:
        await session.commit()
        await session.refresh(category)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Já existe uma categoria com este nome e tipo.",
        ) from None
    return CategoryResponse.model_validate(category)


@router.get("/categories", response_model=list[CategoryResponse])
async def list_categories(
    category_type: str | None = Query(default=None, pattern="^(income|expense)$"),
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[CategoryResponse]:
    query = select(Category).where(Category.user_id == user.id)
    if category_type:
        query = query.where(Category.category_type == category_type)
    result = await session.scalars(query.order_by(Category.name.asc()))
    return [CategoryResponse.model_validate(item) for item in result.all()]


@router.patch("/categories/{category_id}", response_model=CategoryResponse)
async def update_category(
    category_id: uuid.UUID,
    payload: CategoryUpdate,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> CategoryResponse:
    category = await session.scalar(
        select(Category).where(Category.id == category_id, Category.user_id == user.id)
    )
    if category is None:
        raise HTTPException(status_code=404, detail="Categoria não encontrada.")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(category, key, value)
    try:
        await session.commit()
        await session.refresh(category)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=409,
            detail="Já existe uma categoria com este nome e tipo.",
        ) from None
    return CategoryResponse.model_validate(category)


@router.delete("/categories/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_category(
    category_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> None:
    category = await session.scalar(
        select(Category).where(Category.id == category_id, Category.user_id == user.id)
    )
    if category is None:
        raise HTTPException(status_code=404, detail="Categoria não encontrada.")
    counts = await session.execute(
        select(
            select(func.count(Transaction.id)).where(
                Transaction.user_id == user.id, Transaction.category_id == category_id
            ).scalar_subquery(),
            select(func.count(Budget.id)).where(
                Budget.user_id == user.id, Budget.category_id == category_id
            ).scalar_subquery(),
            select(func.count(Recurrence.id)).where(
                Recurrence.user_id == user.id, Recurrence.category_id == category_id
            ).scalar_subquery(),
            select(func.count(ShoppingListItem.id)).where(
                ShoppingListItem.user_id == user.id, ShoppingListItem.category_id == category_id
            ).scalar_subquery(),
        )
    )
    if any(counts.one()):
        raise HTTPException(
            status_code=409,
            detail="Esta categoria está vinculada a registros e não pode ser excluída.",
        )
    await session.delete(category)
    await session.commit()


@router.post(
    "/transactions",
    response_model=TransactionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_transaction(
    payload: TransactionCreate,
    response: Response,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> TransactionResponse:
    user_id = user.id
    existing = await session.scalar(
        select(Transaction).where(
            Transaction.user_id == user_id,
            Transaction.idempotency_key == payload.idempotency_key,
        )
    )
    if existing:
        if _transaction_matches_payload(existing, payload, existing.currency):
            response.status_code = status.HTTP_200_OK
            return TransactionResponse.model_validate(existing)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Esta chave de idempotência já foi utilizada com outros dados.",
        )

    account = await session.scalar(
        select(Account).where(Account.id == payload.account_id, Account.user_id == user_id)
    )
    if account is None:
        raise HTTPException(status_code=404, detail="Conta não encontrada.")
    account_currency = account.currency

    if account.account_type == "credit" and payload.transaction_type == "income":
        raise HTTPException(
            status_code=422,
            detail="Receitas não podem ser lançadas diretamente em uma conta de crédito.",
        )

    if payload.category_id:
        category = await session.scalar(
            select(Category).where(
                Category.id == payload.category_id,
                Category.user_id == user_id,
            )
        )
        if category is None:
            raise HTTPException(status_code=404, detail="Categoria não encontrada.")
        if category.category_type != payload.transaction_type:
            raise HTTPException(
                status_code=422,
                detail="O tipo da categoria não corresponde ao tipo da movimentação.",
            )

    transaction = Transaction(
        user_id=user_id,
        account_id=account.id,
        category_id=payload.category_id,
        transaction_type=payload.transaction_type,
        amount=payload.amount,
        currency=account_currency,
        description=payload.description,
        occurred_at=payload.occurred_at,
        idempotency_key=payload.idempotency_key,
    )
    session.add(transaction)
    try:
        await session.commit()
        await session.refresh(transaction)
    except IntegrityError:
        await session.rollback()
        existing = await session.scalar(
            select(Transaction).where(
                Transaction.user_id == user_id,
                Transaction.idempotency_key == payload.idempotency_key,
            )
        )
        if (
            existing is not None
            and _transaction_matches_payload(existing, payload, account_currency)
        ):
            response.status_code = status.HTTP_200_OK
            return TransactionResponse.model_validate(existing)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Conflito ao registrar movimentação; confira a chave de idempotência.",
        ) from None
    return TransactionResponse.model_validate(transaction)


@router.post(
    "/transactions/import-csv",
    response_model=TransactionCsvImportResponse,
    status_code=status.HTTP_201_CREATED,
)
async def import_transactions_csv(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> TransactionCsvImportResponse:
    """Importa até 500 movimentações em uma única transação atômica."""
    raw = await request.body()
    if not raw or len(raw) > 1_048_576:
        raise HTTPException(status_code=413, detail="O CSV deve ter até 1 MiB.")
    try:
        content = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(
            status_code=422,
            detail="O CSV precisa estar codificado em UTF-8.",
        ) from None

    first_line = content.splitlines()[0] if content.splitlines() else ""
    delimiter = ";" if first_line.count(";") > first_line.count(",") else ","
    reader = csv.DictReader(io.StringIO(content), delimiter=delimiter)
    required = {"account_id", "transaction_type", "amount", "description", "occurred_at"}
    headers = {header.strip().lower() for header in (reader.fieldnames or []) if header}
    if not required.issubset(headers):
        missing = ", ".join(sorted(required - headers))
        raise HTTPException(status_code=422, detail=f"Colunas obrigatórias ausentes: {missing}.")

    rows = list(reader)
    if not rows:
        raise HTTPException(status_code=422, detail="O CSV não contém movimentações.")
    if len(rows) > 500:
        raise HTTPException(
            status_code=413,
            detail="O limite é de 500 movimentações por importação.",
        )

    normalized_rows: list[dict[str, str]] = []
    for row_number, row in enumerate(rows, start=2):
        if None in row or any(value is None for value in row.values()):
            raise HTTPException(
                status_code=422,
                detail=f"Linha {row_number}: quantidade de colunas inválida.",
            )
        normalized_rows.append({
            (key or "").strip().lower(): value.strip()
            for key, value in row.items()
        })

    account_cache: dict[uuid.UUID, Account] = {}
    category_cache: dict[uuid.UUID, Category] = {}
    pending: list[Transaction] = []
    skipped = 0
    canonical_occurrences: dict[str, int] = {}

    for row_number, row in enumerate(normalized_rows, start=2):
        try:
            account_id = uuid.UUID(row["account_id"])
            category_id = uuid.UUID(row["category_id"]) if row.get("category_id") else None
            raw_amount = row["amount"].replace(" ", "")
            if "," in raw_amount and "." in raw_amount:
                raw_amount = raw_amount.replace(".", "").replace(",", ".")
            elif "," in raw_amount:
                raw_amount = raw_amount.replace(",", ".")
            payload = TransactionCreate.model_validate({
                "account_id": account_id,
                "category_id": category_id,
                "transaction_type": row["transaction_type"].lower(),
                "amount": raw_amount,
                "description": row["description"],
                "occurred_at": row["occurred_at"],
                "idempotency_key": "csv-import-placeholder-key",
            })
            canonical = json.dumps(
                [
                    str(payload.account_id),
                    str(payload.category_id or ""),
                    payload.transaction_type,
                    format(payload.amount.quantize(Decimal("0.01")), "f"),
                    payload.description,
                    payload.occurred_at.isoformat(),
                ],
                ensure_ascii=False,
                separators=(",", ":"),
            )
            occurrence = canonical_occurrences.get(canonical, 0)
            canonical_occurrences[canonical] = occurrence + 1
            key = hashlib.sha256(
                f"{user.id}:{canonical}:{occurrence}".encode()
            ).hexdigest()
            legacy_canonical = "|".join((
                str(account_id),
                str(category_id or ""),
                row["transaction_type"].lower(),
                raw_amount,
                row["description"],
                row["occurred_at"],
            ))
            legacy_key = hashlib.sha256(
                f"{user.id}:{row_number}:{legacy_canonical}".encode()
            ).hexdigest()
            payload = payload.model_copy(update={"idempotency_key": key})
        except (KeyError, ValueError, TypeError, ValidationError):
            raise HTTPException(
                status_code=422,
                detail=f"Linha {row_number}: dados inválidos ou incompletos.",
            ) from None

        account = account_cache.get(account_id)
        if account is None:
            account = await session.scalar(
                select(Account).where(Account.id == account_id, Account.user_id == user.id)
            )
            if account is None:
                raise HTTPException(
                    status_code=404,
                    detail=f"Linha {row_number}: conta não encontrada.",
                )
            account_cache[account_id] = account
        if account.account_type == "credit" and payload.transaction_type == "income":
            raise HTTPException(
                status_code=422,
                detail=f"Linha {row_number}: receita não pode ser lançada em conta de crédito.",
            )

        if category_id is not None:
            category = category_cache.get(category_id)
            if category is None:
                category = await session.scalar(
                    select(Category).where(Category.id == category_id, Category.user_id == user.id)
                )
                if category is None:
                    raise HTTPException(
                        status_code=404,
                        detail=f"Linha {row_number}: categoria não encontrada.",
                    )
                category_cache[category_id] = category
            if category.category_type != payload.transaction_type:
                raise HTTPException(
                    status_code=422,
                    detail=f"Linha {row_number}: tipo de categoria incompatível.",
                )

        existing = await session.scalar(
            select(Transaction).where(
                Transaction.user_id == user.id,
                Transaction.idempotency_key.in_([payload.idempotency_key, legacy_key]),
            )
        )
        if existing is not None:
            if not _transaction_matches_payload(existing, payload, account.currency):
                raise HTTPException(
                    status_code=409,
                    detail=f"Linha {row_number}: conflito com uma movimentação já importada.",
                )
            skipped += 1
            continue

        pending.append(Transaction(
            user_id=user.id,
            account_id=account.id,
            category_id=payload.category_id,
            transaction_type=payload.transaction_type,
            amount=payload.amount,
            currency=account.currency,
            description=payload.description,
            occurred_at=payload.occurred_at,
            idempotency_key=payload.idempotency_key,
        ))

    if pending:
        session.add_all(pending)
        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
            raise HTTPException(
                status_code=409,
                detail="Conflito ao importar movimentações; nenhuma linha foi aplicada.",
            ) from None
    else:
        await session.rollback()

    response.status_code = status.HTTP_201_CREATED if pending else status.HTTP_200_OK
    return TransactionCsvImportResponse(
        rows_processed=len(rows),
        created=len(pending),
        skipped=skipped,
    )


@router.get("/transactions/detail/{transaction_id}", response_model=TransactionResponse)
async def get_transaction(
    transaction_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> TransactionResponse:
    transaction = await session.scalar(
        select(Transaction).where(
            Transaction.id == transaction_id,
            Transaction.user_id == user.id,
        )
    )
    if transaction is None:
        raise HTTPException(status_code=404, detail="Movimentação não encontrada.")
    return TransactionResponse.model_validate(transaction)


@router.get("/transactions", response_model=list[TransactionResponse])
async def list_transactions(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    account_id: uuid.UUID | None = None,
    category_id: uuid.UUID | None = None,
    transaction_type: str | None = Query(default=None, pattern="^(income|expense)$"),
    start_at: datetime | None = None,
    end_at: datetime | None = None,
    min_amount: Decimal | None = Query(default=None, gt=0),  # noqa: B008
    max_amount: Decimal | None = Query(default=None, gt=0),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[TransactionResponse]:
    if start_at is not None and (start_at.tzinfo is None or start_at.utcoffset() is None):
        raise HTTPException(status_code=422, detail="start_at precisa conter fuso horário.")
    if end_at is not None and (end_at.tzinfo is None or end_at.utcoffset() is None):
        raise HTTPException(status_code=422, detail="end_at precisa conter fuso horário.")
    if start_at is not None and end_at is not None and end_at < start_at:
        raise HTTPException(status_code=422, detail="end_at não pode ser anterior a start_at.")
    if min_amount is not None and max_amount is not None and max_amount < min_amount:
        raise HTTPException(
            status_code=422, detail="max_amount não pode ser menor que min_amount."
        )

    query = select(Transaction).where(Transaction.user_id == user.id)
    if account_id is not None:
        query = query.where(Transaction.account_id == account_id)
    if category_id is not None:
        query = query.where(Transaction.category_id == category_id)
    if transaction_type is not None:
        query = query.where(Transaction.transaction_type == transaction_type)
    if start_at is not None:
        query = query.where(Transaction.occurred_at >= start_at)
    if end_at is not None:
        query = query.where(Transaction.occurred_at <= end_at)
    if min_amount is not None:
        query = query.where(Transaction.amount >= min_amount)
    if max_amount is not None:
        query = query.where(Transaction.amount <= max_amount)

    result = await session.scalars(
        query.order_by(Transaction.occurred_at.desc(), Transaction.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return [TransactionResponse.model_validate(item) for item in result.all()]


@router.get("/transactions/page", response_model=TransactionPageResponse)
async def page_transactions(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    account_id: uuid.UUID | None = None,
    category_id: uuid.UUID | None = None,
    transaction_type: str | None = Query(default=None, pattern="^(income|expense)$"),
    search: str | None = Query(default=None, max_length=160),
    start_at: datetime | None = None,
    end_at: datetime | None = None,
    min_amount: Decimal | None = Query(default=None, gt=0),  # noqa: B008
    max_amount: Decimal | None = Query(default=None, gt=0),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> TransactionPageResponse:
    if start_at is not None and (start_at.tzinfo is None or start_at.utcoffset() is None):
        raise HTTPException(status_code=422, detail="start_at precisa conter fuso horário.")
    if end_at is not None and (end_at.tzinfo is None or end_at.utcoffset() is None):
        raise HTTPException(status_code=422, detail="end_at precisa conter fuso horário.")
    if start_at is not None and end_at is not None and end_at < start_at:
        raise HTTPException(status_code=422, detail="end_at não pode ser anterior a start_at.")
    if min_amount is not None and max_amount is not None and max_amount < min_amount:
        raise HTTPException(
            status_code=422, detail="max_amount não pode ser menor que min_amount."
        )

    conditions = [Transaction.user_id == user.id]
    if account_id is not None:
        conditions.append(Transaction.account_id == account_id)
    if category_id is not None:
        conditions.append(Transaction.category_id == category_id)
    if transaction_type is not None:
        conditions.append(Transaction.transaction_type == transaction_type)
    if search and search.strip():
        conditions.append(Transaction.description.ilike(f"%{search.strip()}%"))
    if start_at is not None:
        conditions.append(Transaction.occurred_at >= start_at)
    if end_at is not None:
        conditions.append(Transaction.occurred_at <= end_at)
    if min_amount is not None:
        conditions.append(Transaction.amount >= min_amount)
    if max_amount is not None:
        conditions.append(Transaction.amount <= max_amount)

    total = await session.scalar(
        select(func.count(Transaction.id)).where(*conditions)
    )
    result = await session.scalars(
        select(Transaction)
        .where(*conditions)
        .order_by(Transaction.occurred_at.desc(), Transaction.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return TransactionPageResponse(
        items=[TransactionResponse.model_validate(item) for item in result.all()],
        total=total or 0,
        limit=limit,
        offset=offset,
    )


async def _transfer_reversal_response(
    session: AsyncSession, reversal: TransferReversal
) -> TransferReversalResponse:
    result = await session.scalars(
        select(Transaction)
        .where(
            Transaction.user_id == reversal.user_id,
            Transaction.transfer_reversal_id == reversal.id,
        )
        .order_by(Transaction.created_at, Transaction.id)
    )
    return TransferReversalResponse(
        transfer_id=reversal.transfer_id,
        reversal_id=reversal.id,
        occurred_at=reversal.occurred_at,
        reversal_transactions=[
            TransactionResponse.model_validate(item) for item in result.all()
        ],
    )


async def _budget_response(
    session: AsyncSession, user_id, budget: Budget, category: Category, timezone: ZoneInfo
) -> BudgetResponse:
    year, month = (int(part) for part in budget.period.split("-"))
    start = datetime(year, month, 1, tzinfo=timezone).astimezone(UTC)
    end = datetime(year + (month == 12), month % 12 + 1, 1, tzinfo=timezone).astimezone(UTC)
    net_spent = case(
        (Transaction.transaction_type == "expense", Transaction.amount),
        else_=Decimal("0.00"),
    )
    reversed_transactions = select(Transaction.reversal_of_transaction_id).where(
        Transaction.user_id == user_id,
        Transaction.reversal_of_transaction_id.is_not(None),
    )
    spent = await session.scalar(
        select(func.coalesce(func.sum(net_spent), 0)).where(
            Transaction.user_id == user_id,
            Transaction.category_id == budget.category_id,
            Transaction.transaction_type == "expense",
            Transaction.reversal_of_transaction_id.is_(None),
            Transaction.id.not_in(reversed_transactions),
            Transaction.currency == budget.currency,
            Transaction.occurred_at >= start,
            Transaction.occurred_at < end,
            Transaction.transfer_id.is_(None),
            Transaction.transfer_reversal_id.is_(None),
        )
    )
    spent_amount = max(Decimal(spent or 0), Decimal("0.00")).quantize(Decimal("0.01"))
    remaining = (budget.limit_amount - spent_amount).quantize(Decimal("0.01"))
    usage = (spent_amount / budget.limit_amount * Decimal("100")).quantize(Decimal("0.01"))
    if spent_amount > budget.limit_amount:
        budget_status = "over_limit"
    elif spent_amount == budget.limit_amount:
        budget_status = "reached_limit"
    else:
        budget_status = "within_limit"
    return BudgetResponse(
        id=budget.id,
        category_id=budget.category_id,
        category_name=category.name,
        period=budget.period,
        currency=budget.currency,
        limit_amount=budget.limit_amount,
        spent_amount=spent_amount,
        remaining_amount=remaining,
        usage_percent=usage,
        status=budget_status,
        created_at=budget.created_at,
    )


@router.post("/budgets", response_model=BudgetResponse, status_code=status.HTTP_201_CREATED)
async def create_budget(
    payload: BudgetCreate,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
    timezone: ZoneInfo = Depends(get_request_timezone),  # noqa: B008
) -> BudgetResponse:
    category = await session.scalar(
        select(Category).where(
            Category.id == payload.category_id,
            Category.user_id == user.id,
        )
    )
    if category is None:
        raise HTTPException(status_code=404, detail="Categoria não encontrada.")
    if category.category_type != "expense":
        raise HTTPException(
            status_code=422,
            detail="Orçamentos só podem usar categorias de despesa.",
        )
    budget = Budget(user_id=user.id, **payload.model_dump())
    session.add(budget)
    try:
        await session.commit()
        await session.refresh(budget)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Já existe um orçamento para esta categoria neste mês.",
        ) from None
    return await _budget_response(session, user.id, budget, category, timezone)


@router.patch("/budgets/{budget_id}", response_model=BudgetResponse)
async def update_budget(
    budget_id: uuid.UUID,
    payload: BudgetUpdate,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
    timezone: ZoneInfo = Depends(get_request_timezone),  # noqa: B008
) -> BudgetResponse:
    budget = await session.scalar(
        select(Budget).where(Budget.id == budget_id, Budget.user_id == user.id)
    )
    if budget is None:
        raise HTTPException(status_code=404, detail="Orçamento não encontrado.")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(budget, key, value)
    await session.commit()
    await session.refresh(budget)
    category = await session.scalar(
        select(Category).where(Category.id == budget.category_id, Category.user_id == user.id)
    )
    return await _budget_response(session, user.id, budget, category, timezone)


@router.delete("/budgets/{budget_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_budget(
    budget_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> None:
    budget = await session.scalar(
        select(Budget).where(Budget.id == budget_id, Budget.user_id == user.id)
    )
    if budget is None:
        raise HTTPException(status_code=404, detail="Orçamento não encontrado.")
    await session.delete(budget)
    await session.commit()


@router.get("/budgets", response_model=list[BudgetResponse])
async def list_budgets(
    period: str = Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
    timezone: ZoneInfo = Depends(get_request_timezone),  # noqa: B008
) -> list[BudgetResponse]:
    result = await session.execute(
        select(Budget, Category)
        .join(Category, Budget.category_id == Category.id)
        .where(Budget.user_id == user.id, Budget.period == period)
        .order_by(Category.name.asc())
    )
    return [
        await _budget_response(session, user.id, budget, category, timezone)
        for budget, category in result.all()
    ]


@router.post("/transfers", response_model=TransferResponse, status_code=status.HTTP_201_CREATED)
async def create_transfer(
    payload: TransferCreate,
    response: Response,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> TransferResponse:
    user_id = user.id
    existing = await session.scalar(
        select(Transfer).where(
            Transfer.user_id == user_id,
            Transfer.idempotency_key == payload.idempotency_key,
        )
    )
    if existing:
        if _transfer_matches_payload(existing, payload):
            response.status_code = status.HTTP_200_OK
            return TransferResponse.model_validate(existing)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Esta chave de idempotência já foi utilizada com outros dados.",
        )

    if payload.source_account_id == payload.destination_account_id:
        raise HTTPException(
            status_code=422,
            detail="As contas de origem e destino devem ser diferentes.",
        )

    accounts = await session.scalars(
        select(Account).where(
            Account.user_id == user_id,
            Account.id.in_([payload.source_account_id, payload.destination_account_id]),
        )
    )
    account_map = {account.id: account for account in accounts.all()}
    source = account_map.get(payload.source_account_id)
    destination = account_map.get(payload.destination_account_id)
    if source is None or destination is None:
        raise HTTPException(status_code=404, detail="Conta de origem ou destino não encontrada.")
    if source.currency != destination.currency:
        raise HTTPException(
            status_code=422,
            detail="Transferências entre moedas diferentes não são permitidas.",
        )
    if source.account_type == "credit" or destination.account_type == "credit":
        raise HTTPException(
            status_code=422,
            detail="Transferências envolvendo cartão de crédito ainda não são suportadas.",
        )

    transfer = Transfer(
        user_id=user_id,
        source_account_id=source.id,
        destination_account_id=destination.id,
        amount=payload.amount,
        currency=source.currency,
        description=payload.description.strip(),
        idempotency_key=payload.idempotency_key,
        occurred_at=payload.occurred_at,
    )
    session.add(transfer)
    try:
        await session.flush()
        session.add_all(
            [
                Transaction(
                    user_id=user_id,
                    account_id=source.id,
                    category_id=None,
                    transfer_id=transfer.id,
                    transaction_type="expense",
                    amount=payload.amount,
                    currency=source.currency,
                    description=f"Transferência enviada: {payload.description.strip()}",
                    idempotency_key=f"transfer:{transfer.id}:out",
                    occurred_at=payload.occurred_at,
                ),
                Transaction(
                    user_id=user_id,
                    account_id=destination.id,
                    category_id=None,
                    transfer_id=transfer.id,
                    transaction_type="income",
                    amount=payload.amount,
                    currency=destination.currency,
                    description=f"Transferência recebida: {payload.description.strip()}",
                    idempotency_key=f"transfer:{transfer.id}:in",
                    occurred_at=payload.occurred_at,
                ),
            ]
        )
        await session.commit()
        await session.refresh(transfer)
    except IntegrityError:
        await session.rollback()
        existing = await session.scalar(
            select(Transfer).where(
                Transfer.user_id == user_id,
                Transfer.idempotency_key == payload.idempotency_key,
            )
        )
        if existing is not None and _transfer_matches_payload(existing, payload):
            response.status_code = status.HTTP_200_OK
            return TransferResponse.model_validate(existing)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Conflito ao registrar transferência; confira a chave de idempotência.",
        ) from None
    return TransferResponse.model_validate(transfer)


@router.post(
    "/transfers/{transfer_id}/reverse",
    response_model=TransferReversalResponse,
    status_code=status.HTTP_201_CREATED,
)
async def reverse_transfer(
    transfer_id: uuid.UUID,
    response: Response,
    idempotency_key: str = Query(min_length=16, max_length=100),
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> TransferReversalResponse:
    user_id = user.id
    transfer = await session.scalar(
        select(Transfer).where(Transfer.id == transfer_id, Transfer.user_id == user_id).with_for_update()
    )
    if transfer is None:
        raise HTTPException(status_code=404, detail="Transferência não encontrada.")

    existing_reversal = await session.scalar(
        select(TransferReversal).where(
            TransferReversal.user_id == user_id,
            TransferReversal.transfer_id == transfer.id,
        )
    )
    if existing_reversal is not None:
        if existing_reversal.idempotency_key == idempotency_key:
            response.status_code = status.HTTP_200_OK
            return await _transfer_reversal_response(session, existing_reversal)
        raise HTTPException(status_code=409, detail="Esta transferência já foi estornada.")

    duplicate_key = await session.scalar(
        select(TransferReversal).where(
            TransferReversal.user_id == user_id,
            TransferReversal.idempotency_key == idempotency_key,
        )
    )
    if duplicate_key is not None:
        if duplicate_key.transfer_id == transfer.id:
            response.status_code = status.HTTP_200_OK
            return await _transfer_reversal_response(session, duplicate_key)
        raise HTTPException(status_code=409, detail="Esta chave de idempotência já foi utilizada.")

    original_entries = await session.scalars(
        select(Transaction).where(
            Transaction.user_id == user_id,
            Transaction.transfer_id == transfer.id,
        )
    )
    entries = original_entries.all()
    source_entry = next(
        (item for item in entries if item.account_id == transfer.source_account_id),
        None,
    )
    destination_entry = next(
        (item for item in entries if item.account_id == transfer.destination_account_id),
        None,
    )
    if (
        len(entries) != 2
        or source_entry is None
        or destination_entry is None
        or source_entry.transaction_type != "expense"
        or destination_entry.transaction_type != "income"
        or source_entry.amount != transfer.amount
        or destination_entry.amount != transfer.amount
        or source_entry.currency != transfer.currency
        or destination_entry.currency != transfer.currency
    ):
        raise HTTPException(
            status_code=409,
            detail="O histórico da transferência está inconsistente; estorno não realizado.",
        )

    invoice_payment = await session.scalar(
        select(CreditCardInvoicePayment).where(
            CreditCardInvoicePayment.user_id == user_id,
            CreditCardInvoicePayment.transfer_id == transfer.id,
            CreditCardInvoicePayment.reversed_at.is_(None),
        )
    )
    if invoice_payment is not None:
        # Serialize invoice-payment reversal with new payments, which lock this invoice
        # before calculating the outstanding amount.
        await session.scalar(
            select(CreditCardInvoice).where(
                CreditCardInvoice.id == invoice_payment.invoice_id,
                CreditCardInvoice.user_id == user_id,
            ).with_for_update()
        )

    occurred_at = datetime.now(UTC)
    reversal = TransferReversal(
        user_id=user_id,
        transfer_id=transfer.id,
        idempotency_key=idempotency_key,
        occurred_at=occurred_at,
    )
    session.add(reversal)
    try:
        await session.flush()

        source_compensation = Transaction(
            user_id=user_id,
            account_id=transfer.source_account_id,
            category_id=None,
            transfer_reversal_id=reversal.id,
            transaction_type="income",
            amount=transfer.amount,
            currency=transfer.currency,
            description=f"Estorno de transferência recebida: {transfer.description}",
            idempotency_key=f"transfer-reversal:{reversal.id}:source",
            occurred_at=occurred_at,
        )
        destination_compensation = Transaction(
            user_id=user_id,
            account_id=transfer.destination_account_id,
            category_id=None,
            transfer_reversal_id=reversal.id,
            transaction_type="expense",
            amount=transfer.amount,
            currency=transfer.currency,
            description=f"Estorno de transferência enviada: {transfer.description}",
            idempotency_key=f"transfer-reversal:{reversal.id}:destination",
            occurred_at=occurred_at,
        )
        session.add_all([source_compensation, destination_compensation])
        if invoice_payment is not None:
            invoice_payment.reversed_at = occurred_at
        await session.commit()
        await session.refresh(reversal)
        await session.refresh(source_compensation)
        await session.refresh(destination_compensation)
    except IntegrityError:
        await session.rollback()
        existing_reversal = await session.scalar(
            select(TransferReversal).where(
                TransferReversal.user_id == user_id,
                TransferReversal.transfer_id == transfer_id,
            )
        )
        if (
            existing_reversal is not None
            and existing_reversal.idempotency_key == idempotency_key
        ):
            response.status_code = status.HTTP_200_OK
            return await _transfer_reversal_response(session, existing_reversal)
        raise HTTPException(
            status_code=409,
            detail="A transferência já foi estornada ou houve conflito de idempotência.",
        ) from None

    return await _transfer_reversal_response(session, reversal)


@router.post(
    "/transactions/{transaction_id}/reverse",
    response_model=TransactionReversalResponse,
    status_code=status.HTTP_201_CREATED,
)
async def reverse_transaction(
    transaction_id: uuid.UUID,
    response: Response,
    idempotency_key: str = Query(min_length=16, max_length=100),
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> TransactionReversalResponse:
    user_id = user.id
    original = await session.scalar(
        select(Transaction).where(
            Transaction.id == transaction_id,
            Transaction.user_id == user_id,
        ).with_for_update()
    )
    if original is None:
        raise HTTPException(status_code=404, detail="Movimentação não encontrada.")
    if original.reversal_of_transaction_id is not None:
        raise HTTPException(
            status_code=422,
            detail="Um estorno não pode ser estornado novamente.",
        )
    if original.transfer_id is not None or original.transfer_reversal_id is not None:
        raise HTTPException(
            status_code=422,
            detail=(
                "Movimentações de transferência devem ser estornadas pelo fluxo de transferência."
            ),
        )
    if original.idempotency_key.startswith("card-purchase:"):
        raise HTTPException(
            status_code=409,
            detail="O estorno de compras no cartão exige o fluxo de ajuste da fatura, ainda não disponível.",
        )
    existing = await session.scalar(
        select(Transaction).where(
            Transaction.user_id == user_id,
            Transaction.reversal_of_transaction_id == original.id,
        )
    )
    if existing:
        if existing.idempotency_key == idempotency_key:
            response.status_code = status.HTTP_200_OK
            return TransactionReversalResponse(
                original_transaction_id=transaction_id,
                reversal_transaction=TransactionResponse.model_validate(existing),
            )
        raise HTTPException(status_code=409, detail="Esta movimentação já foi estornada.")
    duplicate_key = await session.scalar(
        select(Transaction).where(
            Transaction.user_id == user_id,
            Transaction.idempotency_key == idempotency_key,
        )
    )
    if duplicate_key:
        raise HTTPException(status_code=409, detail="Esta chave de idempotência já foi utilizada.")

    debt_payment = await session.scalar(
        select(DebtPayment).where(
            DebtPayment.user_id == user_id,
            DebtPayment.transaction_id == original.id,
        ).with_for_update()
    )
    debt = None
    if debt_payment is not None:
        debt = await session.scalar(
            select(Debt).where(
                Debt.id == debt_payment.debt_id,
                Debt.user_id == user_id,
            ).with_for_update()
        )
        if debt is None or debt_payment.reversed_at is not None:
            raise HTTPException(status_code=409, detail="O pagamento da dívida já foi revertido ou está inconsistente.")
        if debt.current_balance + debt_payment.amount > debt.original_amount:
            raise HTTPException(status_code=409, detail="O estorno ultrapassaria o saldo original da dívida.")

    statement_entry = await session.scalar(
        select(BankStatementEntry).where(
            BankStatementEntry.user_id == user_id,
            BankStatementEntry.matched_transaction_id == original.id,
        ).with_for_update()
    )
    if statement_entry is not None:
        statement_entry.status = "unmatched"
        statement_entry.matched_transaction_id = None
        statement_entry.matched_at = None

    reversal = Transaction(
        user_id=user_id,
        account_id=original.account_id,
        category_id=original.category_id,
        transaction_type="expense" if original.transaction_type == "income" else "income",
        amount=original.amount,
        currency=original.currency,
        description=f"Estorno da movimentação {original.id}",
        idempotency_key=idempotency_key,
        occurred_at=datetime.now(UTC),
        reversal_of_transaction_id=original.id,
    )
    session.add(reversal)
    if debt_payment is not None and debt is not None:
        debt.current_balance += debt_payment.amount
        if debt.status == "paid":
            debt.status = "active"
        debt.updated_at = datetime.now(UTC)
        debt_payment.reversed_at = datetime.now(UTC)
    try:
        await session.commit()
        await session.refresh(reversal)
    except IntegrityError:
        await session.rollback()
        existing = await session.scalar(
            select(Transaction).where(
                Transaction.user_id == user_id,
                Transaction.reversal_of_transaction_id == transaction_id,
            )
        )
        if existing is not None and existing.idempotency_key == idempotency_key:
            response.status_code = status.HTTP_200_OK
            return TransactionReversalResponse(
                original_transaction_id=transaction_id,
                reversal_transaction=TransactionResponse.model_validate(existing),
            )
        raise HTTPException(status_code=409, detail="A movimentação já foi estornada.") from None
    return TransactionReversalResponse(
        original_transaction_id=original.id,
        reversal_transaction=TransactionResponse.model_validate(reversal),
    )
