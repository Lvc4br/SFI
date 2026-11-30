import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from sfi_api.database import get_session
from sfi_api.dependencies import get_current_user
from sfi_api.models.credit_card import CreditCard, CreditCardInvoice
from sfi_api.models.finance import Account
from sfi_api.models.user import User
from sfi_api.schemas.credit_card import (
    CreditCardCreate,
    CreditCardInvoiceResponse,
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
