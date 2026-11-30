# ruff: noqa: E501
import calendar
import hashlib
import uuid
from datetime import UTC, date, datetime, time
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from sfi_api.database import get_session
from sfi_api.dependencies import get_current_user
from sfi_api.models.credit_card import (
    CreditCard,
    CreditCardInstallment,
    CreditCardInvoice,
    CreditCardInvoicePayment,
    CreditCardPurchase,
)
from sfi_api.models.finance import Account, Category, Transaction, Transfer
from sfi_api.models.user import User
from sfi_api.schemas.credit_card import (
    CreditCardCreate,
    CreditCardInvoicePaymentCreate,
    CreditCardInvoicePaymentResponse,
    CreditCardInvoicePaymentReversalCreate,
    CreditCardInvoicePaymentReversalResponse,
    CreditCardInvoiceResponse,
    CreditCardPurchaseCreate,
    CreditCardPurchaseResponse,
    CreditCardResponse,
)

router = APIRouter(prefix="/credit-cards", tags=["credit-cards"])


@router.post("", response_model=CreditCardResponse, status_code=status.HTTP_201_CREATED)
async def create_credit_card(
    payload: CreditCardCreate,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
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
    return CreditCardResponse(
        id=card.id,
        account_id=card.account_id,
        name=card.name,
        credit_limit=card.credit_limit,
        currency=account.currency,
        closing_day=card.closing_day,
        due_day=card.due_day,
        timezone=card.timezone,
        created_at=card.created_at,
    )


@router.get("", response_model=list[CreditCardResponse])
async def list_credit_cards(
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[CreditCardResponse]:
    cards = await session.execute(
        select(CreditCard, Account.currency)
        .join(Account, Account.id == CreditCard.account_id)
        .where(CreditCard.user_id == user.id, Account.user_id == user.id)
        .order_by(CreditCard.created_at.desc())
    )
    return [
        CreditCardResponse(
            id=card.id,
            account_id=card.account_id,
            name=card.name,
            credit_limit=card.credit_limit,
            currency=currency,
            closing_day=card.closing_day,
            due_day=card.due_day,
            timezone=card.timezone,
            created_at=card.created_at,
        )
        for card, currency in cards.all()
    ]


@router.get("/{card_id}/invoices", response_model=list[CreditCardInvoiceResponse])
async def list_credit_card_invoices(
    card_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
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
    items = []
    for invoice in invoices.all():
        effective_status = await _effective_invoice_status(session, invoice, user.id)
        items.append(
            CreditCardInvoiceResponse.model_validate(invoice).model_copy(
                update={"status": effective_status}
            )
        )
    return items


async def _effective_invoice_status(
    session: AsyncSession,
    invoice: CreditCardInvoice,
    user_id: uuid.UUID,
) -> str:
    if invoice.status == "paid":
        return "paid"
    total = await session.scalar(
        select(func.coalesce(func.sum(CreditCardInstallment.amount), 0)).where(
            CreditCardInstallment.invoice_id == invoice.id,
            CreditCardInstallment.user_id == user_id,
        )
    )
    paid = await session.scalar(
        select(func.coalesce(func.sum(CreditCardInvoicePayment.amount), 0)).where(
            CreditCardInvoicePayment.invoice_id == invoice.id,
            CreditCardInvoicePayment.user_id == user_id,
            CreditCardInvoicePayment.reversed_at.is_(None),
        )
    )
    total_amount = Decimal(total)
    paid_amount = Decimal(paid)
    if total_amount > 0 and paid_amount >= total_amount:
        return "paid"
    now = datetime.now(UTC)
    closing_at = invoice.closing_at
    due_at = invoice.due_at
    if closing_at.tzinfo is None:
        closing_at = closing_at.replace(tzinfo=UTC)
    if due_at.tzinfo is None:
        due_at = due_at.replace(tzinfo=UTC)
    if due_at <= now:
        return "overdue"
    if closing_at <= now:
        return "partially_paid" if paid_amount > 0 else "closed"
    return "partially_paid" if paid_amount > 0 else "open"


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
    response: Response,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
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
            and existing.occurred_at == payload.occurred_at.astimezone(UTC)
        )
        if not same:
            raise HTTPException(status_code=409, detail="Chave de idempotência reutilizada com dados diferentes.")
        response.status_code = status.HTTP_200_OK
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
    card_invoice_ids = select(CreditCardInvoice.id).where(
        CreditCardInvoice.user_id == user.id,
        CreditCardInvoice.credit_card_id == card.id,
    )
    committed_total = await session.scalar(
        select(func.coalesce(func.sum(CreditCardInstallment.amount), 0)).where(
            CreditCardInstallment.user_id == user.id,
            CreditCardInstallment.invoice_id.in_(card_invoice_ids),
        )
    )
    settled_total = await session.scalar(
        select(func.coalesce(func.sum(CreditCardInvoicePayment.amount), 0)).where(
            CreditCardInvoicePayment.user_id == user.id,
            CreditCardInvoicePayment.invoice_id.in_(card_invoice_ids),
            CreditCardInvoicePayment.reversed_at.is_(None),
        )
    )
    credit_used = Decimal(committed_total) - Decimal(settled_total)
    if credit_used + payload.total_amount > card.credit_limit:
        raise HTTPException(status_code=422, detail="A compra excede o limite disponível do cartão.")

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
        else:
            invoice_closing_at = invoice.closing_at
            if invoice_closing_at.tzinfo is None:
                invoice_closing_at = invoice_closing_at.replace(tzinfo=UTC)
            if invoice.status != "open" or invoice_closing_at <= datetime.now(UTC):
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



@router.get(
    "/{card_id}/invoices/{invoice_id}/payments",
    response_model=list[CreditCardInvoicePaymentResponse],
)
async def list_credit_card_invoice_payments(
    card_id: uuid.UUID,
    invoice_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[CreditCardInvoicePaymentResponse]:
    invoice = await session.scalar(
        select(CreditCardInvoice.id).where(
            CreditCardInvoice.id == invoice_id,
            CreditCardInvoice.credit_card_id == card_id,
            CreditCardInvoice.user_id == user.id,
        )
    )
    if invoice is None:
        raise HTTPException(status_code=404, detail="Fatura não encontrada.")
    payments = await session.scalars(
        select(CreditCardInvoicePayment)
        .where(
            CreditCardInvoicePayment.invoice_id == invoice_id,
            CreditCardInvoicePayment.user_id == user.id,
        )
        .order_by(CreditCardInvoicePayment.paid_at.desc())
    )
    return [CreditCardInvoicePaymentResponse.model_validate(item) for item in payments.all()]


@router.post(
    "/{card_id}/invoices/{invoice_id}/payments",
    response_model=CreditCardInvoicePaymentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def pay_credit_card_invoice(
    card_id: uuid.UUID,
    invoice_id: uuid.UUID,
    payload: CreditCardInvoicePaymentCreate,
    response: Response,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> CreditCardInvoicePaymentResponse:
    invoice = await session.scalar(
        select(CreditCardInvoice).where(
            CreditCardInvoice.id == invoice_id,
            CreditCardInvoice.credit_card_id == card_id,
            CreditCardInvoice.user_id == user.id,
        ).with_for_update()
    )
    if invoice is None:
        raise HTTPException(status_code=404, detail="Fatura não encontrada.")

    existing = await session.scalar(
        select(CreditCardInvoicePayment).where(
            CreditCardInvoicePayment.user_id == user.id,
            CreditCardInvoicePayment.idempotency_key == payload.idempotency_key,
        )
    )
    if existing is not None:
        if (
            existing.invoice_id != invoice_id
            or existing.source_account_id != payload.source_account_id
            or existing.amount != payload.amount
            or existing.paid_at != payload.paid_at
        ):
            raise HTTPException(status_code=409, detail="Chave de idempotência reutilizada com outros dados.")
        response.status_code = status.HTTP_200_OK
        return CreditCardInvoicePaymentResponse.model_validate(existing)

    card = await session.scalar(
        select(CreditCard).where(CreditCard.id == card_id, CreditCard.user_id == user.id)
    )
    destination = await session.scalar(
        select(Account).where(Account.id == card.account_id, Account.user_id == user.id)
    )
    source = await session.scalar(
        select(Account).where(
            Account.id == payload.source_account_id,
            Account.user_id == user.id,
        )
    )
    if source is None:
        raise HTTPException(status_code=404, detail="Conta de pagamento não encontrada.")
    if destination is None or source.account_type == "credit":
        raise HTTPException(status_code=422, detail="O pagamento deve sair de uma conta bancária, não de outro cartão.")
    if source.id == destination.id:
        raise HTTPException(status_code=422, detail="A conta de pagamento não pode ser a própria conta do cartão.")
    if source.currency != destination.currency:
        raise HTTPException(status_code=422, detail="A moeda da conta não corresponde à moeda da fatura.")

    invoice_total = await session.scalar(
        select(func.coalesce(func.sum(CreditCardInstallment.amount), 0)).where(
            CreditCardInstallment.invoice_id == invoice_id,
            CreditCardInstallment.user_id == user.id,
        )
    )
    paid_total = await session.scalar(
        select(func.coalesce(func.sum(CreditCardInvoicePayment.amount), 0)).where(
            CreditCardInvoicePayment.invoice_id == invoice_id,
            CreditCardInvoicePayment.user_id == user.id,
            CreditCardInvoicePayment.reversed_at.is_(None),
        )
    )
    outstanding = Decimal(invoice_total) - Decimal(paid_total)
    if outstanding <= 0 or invoice.status == "paid":
        raise HTTPException(status_code=409, detail="Esta fatura já está quitada.")
    if payload.amount > outstanding:
        raise HTTPException(status_code=422, detail="O pagamento excede o saldo pendente da fatura.")

    payment_id = uuid.uuid4()
    transfer_id = uuid.uuid4()
    occurred_at = payload.paid_at
    transfer = Transfer(
        id=transfer_id,
        user_id=user.id,
        source_account_id=source.id,
        destination_account_id=destination.id,
        amount=payload.amount,
        currency=source.currency,
        description=f"Pagamento fatura {invoice.period}",
        idempotency_key="ccpay-" + hashlib.sha256(payload.idempotency_key.encode()).hexdigest(),
        occurred_at=occurred_at,
    )
    payment = CreditCardInvoicePayment(
        id=payment_id,
        user_id=user.id,
        invoice_id=invoice_id,
        source_account_id=source.id,
        transfer_id=transfer_id,
        amount=payload.amount,
        idempotency_key=payload.idempotency_key,
        paid_at=occurred_at,
    )
    session.add_all([
        transfer,
        payment,
        Transaction(
            user_id=user.id,
            account_id=source.id,
            category_id=None,
            transfer_id=transfer_id,
            transaction_type="expense",
            amount=payload.amount,
            currency=source.currency,
            description=f"Pagamento fatura {invoice.period}",
            idempotency_key=f"ccpay-{transfer_id.hex}-out",
            occurred_at=occurred_at,
        ),
        Transaction(
            user_id=user.id,
            account_id=destination.id,
            category_id=None,
            transfer_id=transfer_id,
            transaction_type="income",
            amount=payload.amount,
            currency=destination.currency,
            description=f"Pagamento fatura {invoice.period}",
            idempotency_key=f"ccpay-{transfer_id.hex}-in",
            occurred_at=occurred_at,
        ),
    ])
    new_paid_total = Decimal(paid_total) + payload.amount
    invoice.status = "paid" if new_paid_total == Decimal(invoice_total) else "partially_paid"
    try:
        await session.commit()
        await session.refresh(payment)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Conflito ao registrar o pagamento. Atualize a fatura e tente novamente.") from None
    return CreditCardInvoicePaymentResponse.model_validate(payment)



@router.post(
    "/{card_id}/invoices/{invoice_id}/payments/{payment_id}/reverse",
    response_model=CreditCardInvoicePaymentReversalResponse,
    status_code=status.HTTP_201_CREATED,
)
async def reverse_credit_card_invoice_payment(
    card_id: uuid.UUID,
    invoice_id: uuid.UUID,
    payment_id: uuid.UUID,
    payload: CreditCardInvoicePaymentReversalCreate,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> CreditCardInvoicePaymentReversalResponse:
    invoice = await session.scalar(
        select(CreditCardInvoice).where(
            CreditCardInvoice.id == invoice_id,
            CreditCardInvoice.credit_card_id == card_id,
            CreditCardInvoice.user_id == user.id,
        ).with_for_update()
    )
    if invoice is None:
        raise HTTPException(status_code=404, detail="Fatura não encontrada.")
    payment = await session.scalar(
        select(CreditCardInvoicePayment).where(
            CreditCardInvoicePayment.id == payment_id,
            CreditCardInvoicePayment.invoice_id == invoice_id,
            CreditCardInvoicePayment.user_id == user.id,
        )
    )
    if payment is None:
        raise HTTPException(status_code=404, detail="Pagamento não encontrado.")
    if payment.reversed_at is not None:
        if payment.reversal_idempotency_key == payload.idempotency_key:
            return CreditCardInvoicePaymentReversalResponse(
                payment=CreditCardInvoicePaymentResponse.model_validate(payment),
                reversal_transfer_id=payment.reversal_transfer_id,
                reversed_at=payment.reversed_at,
            )
        raise HTTPException(status_code=409, detail="Este pagamento já foi estornado.")
    duplicate_key = await session.scalar(
        select(CreditCardInvoicePayment).where(
            CreditCardInvoicePayment.user_id == user.id,
            CreditCardInvoicePayment.reversal_idempotency_key == payload.idempotency_key,
        )
    )
    if duplicate_key is not None:
        raise HTTPException(status_code=409, detail="Esta chave de idempotência já foi utilizada.")

    card = await session.scalar(
        select(CreditCard).where(CreditCard.id == card_id, CreditCard.user_id == user.id)
    )
    destination = await session.scalar(
        select(Account).where(Account.id == card.account_id, Account.user_id == user.id)
    )
    source = await session.scalar(
        select(Account).where(Account.id == payment.source_account_id, Account.user_id == user.id)
    )
    if source is None or destination is None:
        raise HTTPException(status_code=409, detail="As contas vinculadas ao pagamento não estão disponíveis.")

    reversed_at = datetime.now(UTC)
    transfer_id = uuid.uuid4()
    reversal_transfer = Transfer(
        id=transfer_id,
        user_id=user.id,
        source_account_id=destination.id,
        destination_account_id=source.id,
        amount=payment.amount,
        currency=destination.currency,
        description=f"Estorno pagamento fatura {invoice.period}",
        idempotency_key="ccpay-rev-" + hashlib.sha256(payload.idempotency_key.encode()).hexdigest(),
        occurred_at=reversed_at,
    )
    session.add_all([
        reversal_transfer,
        Transaction(
            user_id=user.id,
            account_id=destination.id,
            category_id=None,
            transfer_id=transfer_id,
            transaction_type="expense",
            amount=payment.amount,
            currency=destination.currency,
            description=f"Estorno pagamento fatura {invoice.period}",
            idempotency_key=f"ccpay-rev-{transfer_id.hex}-out",
            occurred_at=reversed_at,
        ),
        Transaction(
            user_id=user.id,
            account_id=source.id,
            category_id=None,
            transfer_id=transfer_id,
            transaction_type="income",
            amount=payment.amount,
            currency=source.currency,
            description=f"Estorno pagamento fatura {invoice.period}",
            idempotency_key=f"ccpay-rev-{transfer_id.hex}-in",
            occurred_at=reversed_at,
        ),
    ])
    payment.reversed_at = reversed_at
    payment.reversal_idempotency_key = payload.idempotency_key
    payment.reversal_transfer_id = transfer_id
    invoice_total = await session.scalar(
        select(func.coalesce(func.sum(CreditCardInstallment.amount), 0)).where(
            CreditCardInstallment.invoice_id == invoice_id,
            CreditCardInstallment.user_id == user.id,
        )
    )
    paid_before_reversal = await session.scalar(
        select(func.coalesce(func.sum(CreditCardInvoicePayment.amount), 0)).where(
            CreditCardInvoicePayment.invoice_id == invoice_id,
            CreditCardInvoicePayment.user_id == user.id,
            CreditCardInvoicePayment.reversed_at.is_(None),
        )
    )
    remaining_paid = Decimal(paid_before_reversal) - payment.amount
    invoice.status = (
        ("open" if invoice.closing_at > reversed_at else "closed") if remaining_paid == 0
        else "paid" if remaining_paid == Decimal(invoice_total)
        else "partially_paid"
    )
    try:
        await session.commit()
        await session.refresh(payment)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Conflito ao estornar o pagamento.") from None
    return CreditCardInvoicePaymentReversalResponse(
        payment=CreditCardInvoicePaymentResponse.model_validate(payment),
        reversal_transfer_id=transfer_id,
        reversed_at=reversed_at,
    )
