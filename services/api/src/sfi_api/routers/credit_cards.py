import calendar
import uuid
from datetime import UTC, date, datetime, time
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from sfi_api.database import get_session
from sfi_api.dependencies import get_current_user
from sfi_api.models.finance import (
    Account,
    Category,
    CreditCard,
    CreditCardInstallment,
    CreditCardInvoice,
    CreditCardInvoicePayment,
    CreditCardPurchase,
    CreditCardPurchaseReversal,
    CreditCardPurchaseReversalAllocation,
    Transaction,
    Transfer,
)
from sfi_api.models.user import User
from sfi_api.schemas.credit_card_invoice_line import CreditCardInvoiceLineResponse
from sfi_api.schemas.credit_cards import (
    CreditCardCreate,
    CreditCardInvoicePaymentCreate,
    CreditCardInvoicePaymentResponse,
    CreditCardInvoiceResponse,
    CreditCardPurchaseCreate,
    CreditCardPurchaseResponse,
    CreditCardPurchaseReversalAllocationResponse,
    CreditCardPurchaseReversalCreate,
    CreditCardPurchaseReversalResponse,
    CreditCardResponse,
)

router = APIRouter(prefix="/credit-cards", tags=["credit-cards"])
CENT = Decimal("0.01")


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _month_shift(year: int, month: int, offset: int) -> tuple[int, int]:
    absolute = year * 12 + month - 1 + offset
    return absolute // 12, absolute % 12 + 1


def _clamped_day(year: int, month: int, requested: int) -> date:
    return date(year, month, min(requested, calendar.monthrange(year, month)[1]))


def _invoice_window(purchased_at: datetime, card: CreditCard, offset: int = 0):
    tz = ZoneInfo(card.timezone)
    local_date = purchased_at.astimezone(tz).date()
    year, month = local_date.year, local_date.month
    close_date = _clamped_day(year, month, card.closing_day)
    if local_date > close_date:
        year, month = _month_shift(year, month, 1)
        close_date = _clamped_day(year, month, card.closing_day)
    year, month = _month_shift(year, month, offset)
    close_date = _clamped_day(year, month, card.closing_day)
    prev_year, prev_month = _month_shift(year, month, -1)
    previous_close = _clamped_day(prev_year, prev_month, card.closing_day)
    start_date = date.fromordinal(previous_close.toordinal() + 1)
    due_year, due_month = _month_shift(year, month, 1)
    due_date = _clamped_day(due_year, due_month, card.due_day)
    start = datetime.combine(start_date, time.min, tzinfo=tz)
    end = datetime.combine(close_date, time.max, tzinfo=tz)
    due = datetime.combine(due_date, time.min, tzinfo=tz)
    return start.astimezone(UTC), end.astimezone(UTC), due.astimezone(UTC)


async def _get_or_create_invoice(session: AsyncSession, user_id, card: CreditCard, purchased_at, offset):
    start, end, due = _invoice_window(purchased_at, card, offset)
    invoice = await session.scalar(select(CreditCardInvoice).where(
        CreditCardInvoice.user_id == user_id,
        CreditCardInvoice.credit_card_id == card.id,
        CreditCardInvoice.period_start == start,
    ).with_for_update())
    if invoice is None:
        invoice = CreditCardInvoice(
            user_id=user_id, credit_card_id=card.id,
            period_start=start, period_end=end, due_date=due,
        )
        session.add(invoice)
        await session.flush()
    return invoice


def _invoice_status(total_amount, paid_amount, outstanding, credit_amount, reversal_amount, invoice, card, now):
    timezone = ZoneInfo(card.timezone)
    today_local = now.astimezone(timezone).date()
    due_date_local = _utc(invoice.due_date).astimezone(timezone).date()
    if outstanding == 0 and reversal_amount > 0 and (total_amount == 0 or credit_amount > 0):
        return "credited"
    if outstanding == 0 and total_amount > 0:
        return "paid"
    if outstanding > 0 and today_local > due_date_local:
        return "overdue"
    if paid_amount > 0:
        return "partially_paid"
    if invoice.closed_at is None and now <= _utc(invoice.period_end):
        return "open"
    return "closed"


async def _invoice_totals(session: AsyncSession, user_id, invoice: CreditCardInvoice, card: CreditCard):
    gross_total = await session.scalar(select(func.coalesce(func.sum(CreditCardInstallment.amount), 0)).where(
        CreditCardInstallment.user_id == user_id,
        CreditCardInstallment.invoice_id == invoice.id,
    ))
    reversed_total = await session.scalar(select(func.coalesce(func.sum(CreditCardPurchaseReversalAllocation.amount), 0)).where(
        CreditCardPurchaseReversalAllocation.user_id == user_id,
        CreditCardPurchaseReversalAllocation.invoice_id == invoice.id,
    ))
    paid = await session.scalar(select(func.coalesce(func.sum(CreditCardInvoicePayment.amount), 0)).where(
        CreditCardInvoicePayment.user_id == user_id,
        CreditCardInvoicePayment.invoice_id == invoice.id,
        CreditCardInvoicePayment.reversed_at.is_(None),
    ))
    gross_amount = Decimal(gross_total or 0).quantize(CENT)
    reversal_amount = Decimal(reversed_total or 0).quantize(CENT)
    total_amount = max(gross_amount - reversal_amount, Decimal("0.00")).quantize(CENT)
    paid_amount = Decimal(paid or 0).quantize(CENT)
    outstanding = max(total_amount - paid_amount, Decimal("0.00")).quantize(CENT)
    credit_amount = max(paid_amount - total_amount, Decimal("0.00")).quantize(CENT)
    invoice_status = _invoice_status(
        total_amount, paid_amount, outstanding, credit_amount, reversal_amount,
        invoice, card, datetime.now(UTC),
    )
    return total_amount, paid_amount, outstanding, credit_amount, invoice_status


def _invoice_response(invoice, totals):
    total, paid, outstanding, credit, invoice_status = totals
    return CreditCardInvoiceResponse(
        id=invoice.id, credit_card_id=invoice.credit_card_id,
        period_start=invoice.period_start, period_end=invoice.period_end,
        due_date=invoice.due_date, closed_at=invoice.closed_at,
        total_amount=total, paid_amount=paid,
        outstanding_amount=outstanding, credit_amount=credit, status=invoice_status,
    )

@router.post("", response_model=CreditCardResponse, status_code=status.HTTP_201_CREATED)
async def create_credit_card(
    payload: CreditCardCreate,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    account = await session.scalar(select(Account).where(
        Account.id == payload.account_id, Account.user_id == user.id,
    ))
    if account is None:
        raise HTTPException(status_code=404, detail="Conta não encontrada.")
    if account.account_type != "credit":
        raise HTTPException(status_code=422, detail="O cartão precisa estar vinculado a uma conta do tipo crédito.")
    card = CreditCard(user_id=user.id, **payload.model_dump())
    session.add(card)
    try:
        await session.commit()
        await session.refresh(card)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Esta conta já possui um cartão cadastrado.") from None
    return CreditCardResponse.model_validate(card)


@router.get("", response_model=list[CreditCardResponse])
async def list_credit_cards(
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    result = await session.scalars(select(CreditCard).where(
        CreditCard.user_id == user.id,
    ).order_by(CreditCard.created_at.desc()))
    return [CreditCardResponse.model_validate(card) for card in result.all()]


@router.post("/{card_id}/purchases", response_model=CreditCardPurchaseResponse, status_code=status.HTTP_201_CREATED)
async def create_card_purchase(
    card_id: uuid.UUID,
    payload: CreditCardPurchaseCreate,
    response: Response,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    card = await session.scalar(select(CreditCard).where(
        CreditCard.id == card_id, CreditCard.user_id == user.id,
    ).with_for_update())
    if card is None:
        raise HTTPException(status_code=404, detail="Cartão não encontrado.")
    existing = await session.scalar(select(CreditCardPurchase).where(
        CreditCardPurchase.user_id == user.id,
        CreditCardPurchase.idempotency_key == payload.idempotency_key,
    ))
    if existing:
        same = (
            existing.credit_card_id == card.id
            and existing.category_id == payload.category_id
            and existing.description == payload.description
            and existing.amount == payload.amount
            and existing.installments_count == payload.installments_count
            and _utc(existing.purchased_at) == payload.purchased_at.astimezone(UTC)
        )
        if not same:
            raise HTTPException(status_code=409, detail="Chave de idempotência já usada com outros dados.")
        response.status_code = status.HTTP_200_OK
        return CreditCardPurchaseResponse.model_validate(existing)

    account = await session.scalar(select(Account).where(
        Account.id == card.account_id, Account.user_id == user.id,
    ))
    if account is None or account.account_type != "credit":
        raise HTTPException(status_code=409, detail="A conta vinculada ao cartão não é mais uma conta de crédito.")
    if payload.category_id:
        category = await session.scalar(select(Category).where(
            Category.id == payload.category_id, Category.user_id == user.id,
        ))
        if category is None:
            raise HTTPException(status_code=404, detail="Categoria não encontrada.")
        if category.category_type != "expense":
            raise HTTPException(status_code=422, detail="Compras no cartão exigem uma categoria de despesa.")

    credit_used_expr = case(
        (Transaction.transaction_type == "expense", Transaction.amount),
        else_=-Transaction.amount,
    )
    credit_used = await session.scalar(select(func.coalesce(func.sum(credit_used_expr), 0)).where(
        Transaction.user_id == user.id,
        Transaction.account_id == account.id,
    ))
    if account.opening_balance + Decimal(credit_used or 0) + payload.amount > card.credit_limit:
        raise HTTPException(status_code=422, detail="A compra ultrapassa o limite disponível do cartão.")

    # The original purchase is recorded exactly once as an expense. Installments
    # are future obligations only; paying an invoice is a transfer, not a second expense.
    purchase = CreditCardPurchase(
        user_id=user.id, credit_card_id=card.id, category_id=payload.category_id,
        description=payload.description, amount=payload.amount,
        installments_count=payload.installments_count, currency=account.currency,
        purchased_at=payload.purchased_at, idempotency_key=payload.idempotency_key,
    )
    session.add(purchase)
    try:
        await session.flush()
        cents = int((payload.amount * 100).to_integral_exact())
        base, remainder = divmod(cents, payload.installments_count)
        for number in range(payload.installments_count):
            invoice = await _get_or_create_invoice(
                session, user.id, card, payload.purchased_at, number,
            )
            installment_cents = base + (1 if number < remainder else 0)
            session.add(CreditCardInstallment(
                user_id=user.id, purchase_id=purchase.id, invoice_id=invoice.id,
                installment_number=number + 1,
                amount=(Decimal(installment_cents) / 100).quantize(CENT),
            ))
        session.add(Transaction(
            user_id=user.id, account_id=account.id, category_id=payload.category_id,
            transaction_type="expense", amount=payload.amount, currency=account.currency,
            description=payload.description, idempotency_key=f"card-purchase:{purchase.id}",
            occurred_at=payload.purchased_at,
        ))
        await session.commit()
        await session.refresh(purchase)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Não foi possível registrar a compra; verifique a chave de idempotência.") from None
    return CreditCardPurchaseResponse.model_validate(purchase)



@router.post(
    "/{card_id}/purchases/{purchase_id}/reverse",
    response_model=CreditCardPurchaseReversalResponse,
    status_code=status.HTTP_201_CREATED,
)
async def reverse_card_purchase(
    card_id: uuid.UUID,
    purchase_id: uuid.UUID,
    payload: CreditCardPurchaseReversalCreate,
    response: Response,
    idempotency_key: str,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    if not 16 <= len(idempotency_key) <= 100:
        raise HTTPException(status_code=422, detail="A chave de idempotência deve ter entre 16 e 100 caracteres.")
    card = await session.scalar(select(CreditCard).where(
        CreditCard.id == card_id, CreditCard.user_id == user.id,
    ))
    if card is None:
        raise HTTPException(status_code=404, detail="Cartão não encontrado.")

    duplicate = await session.scalar(select(CreditCardPurchaseReversal).where(
        CreditCardPurchaseReversal.user_id == user.id,
        CreditCardPurchaseReversal.idempotency_key == idempotency_key,
    ))
    if duplicate is not None:
        duplicate_purchase = await session.scalar(select(CreditCardPurchase).where(
            CreditCardPurchase.id == duplicate.purchase_id,
            CreditCardPurchase.credit_card_id == card.id,
            CreditCardPurchase.user_id == user.id,
        ))
        if (
            duplicate.purchase_id != purchase_id
            or duplicate_purchase is None
            or duplicate.reason != payload.reason
            or (payload.reversed_at is not None and _utc(duplicate.reversed_at) != _utc(payload.reversed_at))
        ):
            raise HTTPException(status_code=409, detail="Chave de idempotência já utilizada com outros dados.")
        rows = (await session.execute(
            select(CreditCardPurchaseReversalAllocation, CreditCardInstallment)
            .join(CreditCardInstallment, CreditCardInstallment.id == CreditCardPurchaseReversalAllocation.installment_id)
            .where(
                CreditCardPurchaseReversalAllocation.user_id == user.id,
                CreditCardPurchaseReversalAllocation.reversal_id == duplicate.id,
            )
            .order_by(CreditCardPurchaseReversalAllocation.invoice_id, CreditCardPurchaseReversalAllocation.installment_id)
        )).all()
        response.status_code = status.HTTP_200_OK
        return CreditCardPurchaseReversalResponse(
            id=duplicate.id, purchase_id=duplicate.purchase_id, amount=duplicate.amount,
            currency=duplicate.currency, reason=duplicate.reason, reversed_at=_utc(duplicate.reversed_at),
            allocations=[
                CreditCardPurchaseReversalAllocationResponse(
                    installment_id=allocation.installment_id, invoice_id=allocation.invoice_id,
                    installment_number=installment.installment_number, amount=allocation.amount,
                )
                for allocation, installment in rows
            ],
        )

    purchase = await session.scalar(select(CreditCardPurchase).where(
        CreditCardPurchase.id == purchase_id,
        CreditCardPurchase.credit_card_id == card.id,
        CreditCardPurchase.user_id == user.id,
    ).with_for_update())
    if purchase is None:
        raise HTTPException(status_code=404, detail="Compra não encontrada.")
    existing_reversal = await session.scalar(select(CreditCardPurchaseReversal).where(
        CreditCardPurchaseReversal.user_id == user.id,
        CreditCardPurchaseReversal.purchase_id == purchase.id,
    ))
    if existing_reversal is not None:
        if (
            existing_reversal.idempotency_key != idempotency_key
            or existing_reversal.reason != payload.reason
            or (payload.reversed_at is not None and _utc(existing_reversal.reversed_at) != _utc(payload.reversed_at))
        ):
            raise HTTPException(status_code=409, detail="Esta compra já possui estorno registrado.")
        rows = (await session.execute(
            select(CreditCardPurchaseReversalAllocation, CreditCardInstallment)
            .join(CreditCardInstallment, CreditCardInstallment.id == CreditCardPurchaseReversalAllocation.installment_id)
            .where(
                CreditCardPurchaseReversalAllocation.user_id == user.id,
                CreditCardPurchaseReversalAllocation.reversal_id == existing_reversal.id,
            )
            .order_by(CreditCardPurchaseReversalAllocation.invoice_id, CreditCardPurchaseReversalAllocation.installment_id)
        )).all()
        response.status_code = status.HTTP_200_OK
        return CreditCardPurchaseReversalResponse(
            id=existing_reversal.id, purchase_id=existing_reversal.purchase_id,
            amount=existing_reversal.amount, currency=existing_reversal.currency,
            reason=existing_reversal.reason, reversed_at=_utc(existing_reversal.reversed_at),
            allocations=[
                CreditCardPurchaseReversalAllocationResponse(
                    installment_id=allocation.installment_id, invoice_id=allocation.invoice_id,
                    installment_number=installment.installment_number, amount=allocation.amount,
                )
                for allocation, installment in rows
            ],
        )

    installments = list((await session.scalars(select(CreditCardInstallment).where(
        CreditCardInstallment.user_id == user.id,
        CreditCardInstallment.purchase_id == purchase.id,
    ).order_by(CreditCardInstallment.id).with_for_update())).all())
    if not installments or sum((item.amount for item in installments), Decimal("0.00")) != purchase.amount:
        raise HTTPException(status_code=409, detail="As parcelas não correspondem ao valor original da compra.")

    invoice_ids = sorted({item.invoice_id for item in installments}, key=str)
    invoices = list((await session.scalars(select(CreditCardInvoice).where(
        CreditCardInvoice.user_id == user.id,
        CreditCardInvoice.id.in_(invoice_ids),
    ).order_by(CreditCardInvoice.id).with_for_update())).all())
    if len(invoices) != len(invoice_ids):
        raise HTTPException(status_code=409, detail="Histórico de faturas inconsistente.")

    account = await session.scalar(select(Account).where(
        Account.id == card.account_id, Account.user_id == user.id,
    ))
    original = await session.scalar(select(Transaction).where(
        Transaction.user_id == user.id,
        Transaction.account_id == card.account_id,
        Transaction.idempotency_key == f"card-purchase:{purchase.id}",
        Transaction.transaction_type == "expense",
        Transaction.amount == purchase.amount,
        Transaction.currency == purchase.currency,
        Transaction.reversal_of_transaction_id.is_(None),
    ).with_for_update())
    if account is None or account.account_type != "credit" or original is None:
        raise HTTPException(status_code=409, detail="Lançamento financeiro original inconsistente; estorno bloqueado.")

    reversal_at = payload.reversed_at or datetime.now(UTC)
    reversal = CreditCardPurchaseReversal(
        user_id=user.id, purchase_id=purchase.id, amount=purchase.amount,
        currency=purchase.currency, idempotency_key=idempotency_key,
        reason=payload.reason, reversed_at=reversal_at,
    )
    session.add(reversal)
    try:
        await session.flush()
        session.add_all([
            CreditCardPurchaseReversalAllocation(
                user_id=user.id, reversal_id=reversal.id,
                installment_id=installment.id, invoice_id=installment.invoice_id,
                amount=installment.amount,
            )
            for installment in installments
        ])
        session.add(Transaction(
            user_id=user.id, account_id=account.id,
            transaction_type="income", amount=purchase.amount, currency=purchase.currency,
            description=f"Estorno de compra no cartão: {purchase.description}",
            idempotency_key=f"card-purchase-reversal:{reversal.id}",
            occurred_at=reversal_at,
            reversal_of_transaction_id=original.id,
        ))
        await session.commit()
        await session.refresh(reversal)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Conflito ao registrar estorno; confira a chave de idempotência.") from None

    rows = (await session.execute(
        select(CreditCardPurchaseReversalAllocation, CreditCardInstallment)
        .join(CreditCardInstallment, CreditCardInstallment.id == CreditCardPurchaseReversalAllocation.installment_id)
        .where(
            CreditCardPurchaseReversalAllocation.user_id == user.id,
            CreditCardPurchaseReversalAllocation.reversal_id == reversal.id,
        )
        .order_by(CreditCardPurchaseReversalAllocation.invoice_id, CreditCardPurchaseReversalAllocation.installment_id)
    )).all()
    return CreditCardPurchaseReversalResponse(
        id=reversal.id, purchase_id=reversal.purchase_id, amount=reversal.amount,
        currency=reversal.currency, reason=reversal.reason, reversed_at=_utc(reversal.reversed_at),
        allocations=[
            CreditCardPurchaseReversalAllocationResponse(
                installment_id=allocation.installment_id, invoice_id=allocation.invoice_id,
                installment_number=installment.installment_number, amount=allocation.amount,
            )
            for allocation, installment in rows
        ],
    )

@router.get("/{card_id}/invoices", response_model=list[CreditCardInvoiceResponse])
async def list_card_invoices(
    card_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    card = await session.scalar(select(CreditCard).where(
        CreditCard.id == card_id, CreditCard.user_id == user.id,
    ))
    if card is None:
        raise HTTPException(status_code=404, detail="Cartão não encontrado.")
    invoices = await session.scalars(select(CreditCardInvoice).where(
        CreditCardInvoice.user_id == user.id,
        CreditCardInvoice.credit_card_id == card.id,
    ).order_by(CreditCardInvoice.period_start.desc()))
    return [
        _invoice_response(invoice, await _invoice_totals(session, user.id, invoice, card))
        for invoice in invoices.all()
    ]


@router.get("/{card_id}/invoices/{invoice_id}/installments", response_model=list[CreditCardInvoiceLineResponse])
async def list_invoice_installments(
    card_id: uuid.UUID,
    invoice_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    card = await session.scalar(select(CreditCard).where(
        CreditCard.id == card_id, CreditCard.user_id == user.id,
    ))
    if card is None:
        raise HTTPException(status_code=404, detail="Cartão não encontrado.")
    invoice = await session.scalar(select(CreditCardInvoice).where(
        CreditCardInvoice.id == invoice_id,
        CreditCardInvoice.credit_card_id == card.id,
        CreditCardInvoice.user_id == user.id,
    ))
    if invoice is None:
        raise HTTPException(status_code=404, detail="Fatura não encontrada.")
    result = await session.execute(
        select(
            CreditCardInstallment,
            CreditCardPurchase,
            func.coalesce(func.sum(CreditCardPurchaseReversalAllocation.amount), 0),
        )
        .join(CreditCardPurchase, CreditCardPurchase.id == CreditCardInstallment.purchase_id)
        .outerjoin(
            CreditCardPurchaseReversalAllocation,
            (CreditCardPurchaseReversalAllocation.installment_id == CreditCardInstallment.id)
            & (CreditCardPurchaseReversalAllocation.user_id == user.id),
        )
        .where(
            CreditCardInstallment.user_id == user.id,
            CreditCardInstallment.invoice_id == invoice.id,
            CreditCardPurchase.credit_card_id == card.id,
        )
        .group_by(CreditCardInstallment.id, CreditCardPurchase.id)
        .order_by(
            CreditCardInstallment.installment_number.asc(),
            CreditCardPurchase.purchased_at.asc(),
        )
    )
    return [
        CreditCardInvoiceLineResponse(
            id=installment.id,
            purchase_id=purchase.id,
            installment_number=installment.installment_number,
            amount=installment.amount,
            reversed_amount=Decimal(reversed_amount).quantize(CENT),
            net_amount=max(installment.amount - Decimal(reversed_amount), Decimal("0.00")).quantize(CENT),
            description=purchase.description,
            purchased_at=purchase.purchased_at,
            category_id=purchase.category_id,
        )
        for installment, purchase, reversed_amount in result.all()
    ]


@router.post("/{card_id}/invoices/{invoice_id}/payments", response_model=CreditCardInvoicePaymentResponse, status_code=status.HTTP_201_CREATED)
async def pay_card_invoice(
    card_id: uuid.UUID,
    invoice_id: uuid.UUID,
    payload: CreditCardInvoicePaymentCreate,
    response: Response,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    card = await session.scalar(select(CreditCard).where(
        CreditCard.id == card_id, CreditCard.user_id == user.id,
    ))
    if card is None:
        raise HTTPException(status_code=404, detail="Cartão não encontrado.")
    invoice = await session.scalar(select(CreditCardInvoice).where(
        CreditCardInvoice.id == invoice_id,
        CreditCardInvoice.credit_card_id == card.id,
        CreditCardInvoice.user_id == user.id,
    ).with_for_update())
    if invoice is None:
        raise HTTPException(status_code=404, detail="Fatura não encontrada.")
    duplicate = await session.scalar(select(CreditCardInvoicePayment).join(
        Transfer, Transfer.id == CreditCardInvoicePayment.transfer_id,
    ).where(
        CreditCardInvoicePayment.user_id == user.id,
        Transfer.idempotency_key == payload.idempotency_key,
    ))
    if duplicate:
        original_transfer = await session.scalar(
            select(Transfer).where(
                Transfer.id == duplicate.transfer_id,
                Transfer.user_id == user.id,
            )
        )
        if (
            duplicate.invoice_id != invoice.id
            or duplicate.amount != payload.amount
            or original_transfer is None
            or original_transfer.source_account_id != payload.source_account_id
            or _utc(original_transfer.occurred_at) != payload.paid_at
        ):
            raise HTTPException(status_code=409, detail="Chave de idempotência já utilizada.")
        totals = await _invoice_totals(session, user.id, invoice, card)
        response.status_code = status.HTTP_200_OK
        return CreditCardInvoicePaymentResponse(
            invoice_id=invoice.id, transfer_id=duplicate.transfer_id,
            amount=duplicate.amount, paid_at=_utc(duplicate.paid_at),
            outstanding_amount=totals[2], status=totals[4],
        )

    _, _, outstanding, _, _ = await _invoice_totals(session, user.id, invoice, card)
    if outstanding <= 0:
        raise HTTPException(status_code=409, detail="A fatura não possui saldo pendente para pagamento.")
    if payload.amount > outstanding:
        raise HTTPException(status_code=422, detail="O pagamento não pode superar o saldo pendente da fatura.")

    source = await session.scalar(select(Account).where(
        Account.id == payload.source_account_id, Account.user_id == user.id,
    ))
    destination = await session.scalar(select(Account).where(
        Account.id == card.account_id, Account.user_id == user.id,
    ))
    if source is None or destination is None:
        raise HTTPException(status_code=404, detail="Conta de pagamento não encontrada.")
    if source.account_type == "credit":
        raise HTTPException(status_code=422, detail="O pagamento deve sair de uma conta bancária ou carteira, não de outro cartão.")
    if source.currency != destination.currency:
        raise HTTPException(status_code=422, detail="A moeda da conta e da fatura precisa ser igual.")

    transfer = Transfer(
        user_id=user.id, source_account_id=source.id, destination_account_id=destination.id,
        amount=payload.amount, currency=source.currency,
        description=f"Pagamento de fatura: {card.name}",
        idempotency_key=payload.idempotency_key, occurred_at=payload.paid_at,
    )
    session.add(transfer)
    try:
        await session.flush()
        session.add_all([
            Transaction(
                user_id=user.id, account_id=source.id, transfer_id=transfer.id,
                transaction_type="expense", amount=payload.amount, currency=source.currency,
                description=f"Pagamento de fatura: {card.name}",
                idempotency_key=f"transfer:{transfer.id}:out", occurred_at=payload.paid_at,
            ),
            Transaction(
                user_id=user.id, account_id=destination.id, transfer_id=transfer.id,
                transaction_type="income", amount=payload.amount, currency=destination.currency,
                description=f"Crédito de pagamento de fatura: {card.name}",
                idempotency_key=f"transfer:{transfer.id}:in", occurred_at=payload.paid_at,
            ),
        ])
        payment = CreditCardInvoicePayment(
            user_id=user.id, invoice_id=invoice.id, transfer_id=transfer.id,
            amount=payload.amount, paid_at=payload.paid_at,
        )
        session.add(payment)
        await session.commit()
        await session.refresh(payment)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Conflito ao registrar pagamento; confira a chave de idempotência.") from None
    totals = await _invoice_totals(session, user.id, invoice, card)
    return CreditCardInvoicePaymentResponse(
        invoice_id=invoice.id, transfer_id=transfer.id, amount=payload.amount,
        paid_at=payload.paid_at, outstanding_amount=totals[2], status=totals[4],
    )
