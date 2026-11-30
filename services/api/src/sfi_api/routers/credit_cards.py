import calendar
import uuid
from datetime import UTC, date, datetime, time
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from sfi_api.database import get_session
from sfi_api.dependencies import get_current_user
from sfi_api.models.credit_card import (
    CreditCard,
    CreditCardInstallment,
    CreditCardInvoice,
    CreditCardPurchase,
)
from sfi_api.models.finance import Account, Category, Transaction
from sfi_api.models.user import User
from sfi_api.schemas.credit_card import (
    CreditCardCreate,
    CreditCardInvoiceResponse,
    CreditCardPurchaseCreate,
    CreditCardPurchaseResponse,
    CreditCardResponse,
)

router = APIRouter(prefix="/credit-cards", tags=["credit-cards"])


@router.post("", response_model=CreditCardResponse, status_code=status.HTTP_201_CREATED)
async def create_credit_card(
    payload: CreditCardCreate,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
) -> CreditCardResponse:
    account = await session.scalar(
        select(Account).where(
            Account.id == payload.account_id,
            Account.user_id == user.id,
        )
    )
    if account is None:
        raise HTTPException(status_code=404, detail="Conta não encontrada.")
    if account.account_type != "credit":
        raise HTTPException(
            status_code=422,
            detail="O cartão precisa estar vinculado a uma conta do tipo crédito.",
        )
    card = CreditCard(user_id=user.id, **payload.model_dump())
    session.add(card)
    try:
        await session.commit()
        await session.refresh(card)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=409,
            detail="Esta conta já possui um cartão cadastrado.",
        ) from None
    return CreditCardResponse.model_validate(card)


@router.get("", response_model=list[CreditCardResponse])
async def list_credit_cards(
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
) -> list[CreditCardResponse]:
    cards = await session.scalars(
        select(CreditCard)
        .where(CreditCard.user_id == user.id)
        .order_by(CreditCard.created_at.desc())
    )
    return [CreditCardResponse.model_validate(card) for card in cards.all()]


@router.get("/{card_id}/invoices", response_model=list[CreditCardInvoiceResponse])
async def list_credit_card_invoices(
    card_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
) -> list[CreditCardInvoiceResponse]:
    card = await session.scalar(
        select(CreditCard.id).where(
            CreditCard.id == card_id,
            CreditCard.user_id == user.id,
        )
    )
    if card is None:
        raise HTTPException(status_code=404, detail="Cartão não encontrado.")
    invoices = await session.scalars(
        select(CreditCardInvoice)
        .where(
            CreditCardInvoice.credit_card_id == card_id,
            CreditCardInvoice.user_id == user.id,
        )
        .order_by(CreditCardInvoice.period.desc())
    )
    return [CreditCardInvoiceResponse.model_validate(invoice) for invoice in invoices.all()]


def _add_months(value: date, months: int) -> date:
    month_index = value.month - 1 + months
    year = value.year + month_index // 12
    month = month_index % 12 + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _statement_period(card: CreditCard, occurred_at: datetime) -> date:
    local_date = occurred_at.astimezone(ZoneInfo(card.timezone)).date()
    base = local_date.replace(day=1)
    if local_date.day > card.closing_day:
        return _add_months(base, 1)
    return base


def _invoice_timestamps(card: CreditCard, period_start: date) -> tuple[datetime, datetime]:
    zone = ZoneInfo(card.timezone)
    closing_day = min(card.closing_day, calendar.monthrange(period_start.year, period_start.month)[1])
    closing_date = period_start.replace(day=closing_day)
    due_period = period_start if card.due_day > card.closing_day else _add_months(period_start, 1)
    due_day = min(card.due_day, calendar.monthrange(due_period.year, due_period.month)[1])
    due_date = due_period.replace(day=due_day)
    return (
        datetime.combine(closing_date, time(23, 59, 59), tzinfo=zone),
        datetime.combine(due_date, time(23, 59, 59), tzinfo=zone),
    )


@router.post("/{card_id}/purchases", response_model=CreditCardPurchaseResponse, status_code=status.HTTP_201_CREATED)
async def create_credit_card_purchase(
    card_id: uuid.UUID,
    payload: CreditCardPurchaseCreate,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
) -> CreditCardPurchaseResponse:
    card = await session.scalar(
        select(CreditCard).where(CreditCard.id == card_id, CreditCard.user_id == user.id)
    )
    if card is None:
        raise HTTPException(status_code=404, detail="Cartão não encontrado.")

    existing = await session.scalar(
        select(CreditCardPurchase).where(
            CreditCardPurchase.user_id == user.id,
            CreditCardPurchase.idempotency_key == payload.idempotency_key,
        )
    )
    if existing is not None:
        same = (
            existing.credit_card_id == card_id
            and existing.category_id == payload.category_id
            and existing.description == payload.description
            and existing.total_amount == payload.total_amount
            and existing.installment_count == payload.installment_count
        )
        if not same:
            raise HTTPException(status_code=409, detail="Chave de idempotência reutilizada com dados diferentes.")
        installments = await session.scalars(
            select(CreditCardInstallment)
            .where(CreditCardInstallment.purchase_id == existing.id, CreditCardInstallment.user_id == user.id)
            .order_by(CreditCardInstallment.installment_number)
        )
        return CreditCardPurchaseResponse(
            **{key: getattr(existing, key) for key in ("id", "credit_card_id", "description", "total_amount", "installment_count", "occurred_at")},
            installments=list(installments.all()),
        )

    account = await session.scalar(
        select(Account).where(Account.id == card.account_id, Account.user_id == user.id)
    )
    if account is None or account.account_type != "credit":
        raise HTTPException(status_code=409, detail="A conta vinculada ao cartão não está disponível.")

    if payload.category_id is not None:
        category = await session.scalar(
            select(Category).where(
                Category.id == payload.category_id,
                Category.user_id == user.id,
            )
        )
        if category is None:
            raise HTTPException(status_code=404, detail="Categoria não encontrada.")
        if category.category_type != "expense":
            raise HTTPException(status_code=422, detail="A categoria da compra precisa ser de despesa.")

    total_cents = int((payload.total_amount * 100).quantize(Decimal("1")))
    base_cents, remainder = divmod(total_cents, payload.installment_count)
    amounts = [
        Decimal(base_cents + (1 if index < remainder else 0)) / Decimal(100)
        for index in range(payload.installment_count)
    ]
    first_period = _statement_period(card, payload.occurred_at)
    invoices: list[CreditCardInvoice] = []
    for index in range(payload.installment_count):
        period_date = _add_months(first_period, index)
        period = period_date.strftime("%Y-%m")
        invoice = await session.scalar(
            select(CreditCardInvoice).where(
                CreditCardInvoice.user_id == user.id,
                CreditCardInvoice.credit_card_id == card.id,
                CreditCardInvoice.period == period,
            )
        )
        if invoice is None:
            closing_at, due_at = _invoice_timestamps(card, period_date)
            invoice = CreditCardInvoice(
                user_id=user.id,
                credit_card_id=card.id,
                period=period,
                closing_at=closing_at,
                due_at=due_at,
                status="open",
            )
            session.add(invoice)
            await session.flush()
        elif invoice.status != "open":
            raise HTTPException(status_code=409, detail="A fatura de destino já foi fechada.")
        invoices.append(invoice)

    purchase = CreditCardPurchase(
        user_id=user.id,
        credit_card_id=card.id,
        invoice_id=invoices[0].id,
        category_id=payload.category_id,
        description=payload.description,
        total_amount=payload.total_amount,
        installment_count=payload.installment_count,
        occurred_at=payload.occurred_at.astimezone(UTC),
        idempotency_key=payload.idempotency_key,
    )
    session.add(purchase)
    await session.flush()

    installment_rows = []
    for index, amount in enumerate(amounts):
        installment = CreditCardInstallment(
            user_id=user.id,
            purchase_id=purchase.id,
            invoice_id=invoices[index].id,
            installment_number=index + 1,
            amount=amount,
        )
        session.add(installment)
        installment_rows.append(installment)

    # One accounting expense records the purchase exactly once. Invoice
    # payments will be transfers, never a second expense.
    transaction = Transaction(
        user_id=user.id,
        account_id=account.id,
        category_id=payload.category_id,
        transaction_type="expense",
        amount=payload.total_amount,
        currency=account.currency,
        description=payload.description,
        idempotency_key=f"cc-purchase-{purchase.id.hex}",
        occurred_at=payload.occurred_at.astimezone(UTC),
    )
    session.add(transaction)
    try:
        await session.commit()
        await session.refresh(purchase)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Não foi possível registrar a compra. Verifique a chave de idempotência.") from None

    return CreditCardPurchaseResponse(
        **{key: getattr(purchase, key) for key in ("id", "credit_card_id", "description", "total_amount", "installment_count", "occurred_at")},
        installments=installment_rows,
    )
