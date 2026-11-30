# ruff: noqa: E501
import uuid
from datetime import UTC, datetime
from decimal import Decimal, ROUND_HALF_UP
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from sfi_api.database import get_session
from sfi_api.dependencies import get_current_user
from sfi_api.models.finance import Account, Transaction
from sfi_api.models.investments import (
    EconomicIndicator,
    InvestmentAsset,
    InvestmentTransaction,
    MarketQuote,
)
from sfi_api.models.user import User
from sfi_api.schemas.investments import (
    EconomicIndicatorCreate, EconomicIndicatorResponse,
    InvestmentAssetCreate, InvestmentAssetResponse,
    InvestmentTransactionCreate, InvestmentTransactionResponse,
    MarketQuoteCreate, MarketQuoteResponse, PortfolioAssetSummary,
    PortfolioSummaryResponse,
)

router = APIRouter(tags=["investments"])


@router.post("/investments/assets", response_model=InvestmentAssetResponse, status_code=status.HTTP_201_CREATED)
async def create_investment_asset(
    payload: InvestmentAssetCreate,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> InvestmentAssetResponse:
    asset = InvestmentAsset(
        user_id=user.id,
        symbol=payload.symbol.strip().upper(),
        name=payload.name.strip(),
        asset_type=payload.asset_type,
        currency=payload.currency,
    )
    session.add(asset)
    try:
        await session.commit()
        await session.refresh(asset)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Este ativo já está cadastrado para sua conta.") from None
    return InvestmentAssetResponse.model_validate(asset)


@router.get("/investments/assets", response_model=list[InvestmentAssetResponse])
async def list_investment_assets(
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[InvestmentAssetResponse]:
    assets = await session.scalars(
        select(InvestmentAsset).where(InvestmentAsset.user_id == user.id).order_by(InvestmentAsset.symbol)
    )
    return [InvestmentAssetResponse.model_validate(asset) for asset in assets.all()]


@router.post(
    "/investments/assets/{asset_id}/transactions",
    response_model=InvestmentTransactionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_investment_transaction(
    asset_id: uuid.UUID,
    payload: InvestmentTransactionCreate,
    response: Response,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> InvestmentTransactionResponse:
    asset = await session.scalar(
        select(InvestmentAsset).where(
            InvestmentAsset.id == asset_id,
            InvestmentAsset.user_id == user.id,
        ).with_for_update()
    )
    if asset is None:
        raise HTTPException(status_code=404, detail="Ativo não encontrado.")
    existing = await session.scalar(
        select(InvestmentTransaction).where(
            InvestmentTransaction.user_id == user.id,
            InvestmentTransaction.idempotency_key == payload.idempotency_key,
        )
    )
    if existing is not None:
        if (
            existing.asset_id != asset_id
            or existing.account_id != payload.account_id
            or existing.transaction_type != payload.transaction_type
            or existing.quantity != payload.quantity
            or existing.unit_price != payload.unit_price
            or existing.fees != payload.fees
            or existing.occurred_at != payload.occurred_at
        ):
            raise HTTPException(status_code=409, detail="Chave de idempotência reutilizada com outros dados.")
        response.status_code = status.HTTP_200_OK
        return InvestmentTransactionResponse.model_validate(existing)

    account = await session.scalar(
        select(Account).where(Account.id == payload.account_id, Account.user_id == user.id)
    )
    if account is None:
        raise HTTPException(status_code=404, detail="Conta de liquidação não encontrada.")
    if account.account_type == "credit":
        raise HTTPException(status_code=422, detail="Use uma conta de liquidação que não seja cartão de crédito.")
    if account.currency != asset.currency:
        raise HTTPException(status_code=422, detail="A moeda da conta precisa corresponder à moeda do ativo.")

    gross_amount = payload.quantity * payload.unit_price
    if payload.transaction_type == "buy":
        total_amount = (gross_amount + payload.fees).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if total_amount <= 0:
            raise HTTPException(status_code=422, detail="O valor da compra precisa ser de pelo menos R$ 0,01.")
        new_quantity = asset.quantity + payload.quantity
        asset.average_cost = (
            asset.quantity * asset.average_cost + gross_amount + payload.fees
        ) / new_quantity
        asset.quantity = new_quantity
        ledger_type = "expense"
        realized_gain = None
    else:
        if payload.quantity > asset.quantity:
            raise HTTPException(status_code=422, detail="Quantidade vendida maior que a posição disponível.")
        total_amount = (gross_amount - payload.fees).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if total_amount <= 0:
            raise HTTPException(status_code=422, detail="Taxas não podem ser iguais ou maiores que o valor da venda.")
        realized_gain = ((payload.unit_price - asset.average_cost) * payload.quantity - payload.fees).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        asset.quantity -= payload.quantity
        if asset.quantity == 0:
            asset.average_cost = Decimal("0")
        ledger_type = "income"
    asset.updated_at = datetime.now(UTC)

    ledger = Transaction(
        user_id=user.id,
        account_id=account.id,
        category_id=None,
        transaction_type=ledger_type,
        amount=total_amount,
        currency=asset.currency,
        description=f"{'Compra' if payload.transaction_type == 'buy' else 'Venda'} de {asset.symbol}",
        idempotency_key=f"investment-{uuid.uuid4().hex}",
        occurred_at=payload.occurred_at,
    )
    session.add(ledger)
    await session.flush()
    investment_transaction = InvestmentTransaction(
        user_id=user.id,
        asset_id=asset.id,
        account_id=account.id,
        ledger_transaction_id=ledger.id,
        transaction_type=payload.transaction_type,
        quantity=payload.quantity,
        unit_price=payload.unit_price,
        fees=payload.fees,
        total_amount=total_amount,
        realized_gain=realized_gain,
        currency=asset.currency,
        occurred_at=payload.occurred_at,
        idempotency_key=payload.idempotency_key,
    )
    session.add(investment_transaction)
    try:
        await session.commit()
        await session.refresh(investment_transaction)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Conflito ao registrar a operação de investimento.") from None
    return InvestmentTransactionResponse.model_validate(investment_transaction)


@router.post(
    "/investments/assets/{asset_id}/quotes",
    response_model=MarketQuoteResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_market_quote(
    asset_id: uuid.UUID,
    payload: MarketQuoteCreate,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> MarketQuoteResponse:
    asset = await session.scalar(
        select(InvestmentAsset).where(InvestmentAsset.id == asset_id, InvestmentAsset.user_id == user.id)
    )
    if asset is None:
        raise HTTPException(status_code=404, detail="Ativo não encontrado.")
    if payload.as_of > datetime.now(UTC):
        raise HTTPException(status_code=422, detail="A data da cotação não pode estar no futuro.")
    quote = MarketQuote(
        user_id=user.id,
        asset_id=asset.id,
        price=payload.price,
        currency=asset.currency,
        source=payload.source.strip(),
        as_of=payload.as_of,
    )
    session.add(quote)
    try:
        await session.commit()
        await session.refresh(quote)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Já existe uma cotação para este ativo nesta data.") from None
    return MarketQuoteResponse.model_validate(quote)


@router.get("/investments/portfolio", response_model=PortfolioSummaryResponse)
async def get_investment_portfolio(
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> PortfolioSummaryResponse:
    assets = await session.scalars(
        select(InvestmentAsset).where(InvestmentAsset.user_id == user.id).order_by(InvestmentAsset.symbol)
    )
    summaries = []
    totals: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    for asset in assets.all():
        quote = await session.scalar(
            select(MarketQuote)
            .where(MarketQuote.user_id == user.id, MarketQuote.asset_id == asset.id)
            .order_by(MarketQuote.as_of.desc())
            .limit(1)
        )
        market_value = quote.price * asset.quantity if quote is not None else None
        cost_basis = asset.average_cost * asset.quantity
        unrealized = market_value - cost_basis if market_value is not None else None
        if market_value is not None:
            totals[asset.currency] += market_value
        summaries.append(
            PortfolioAssetSummary(
                asset=InvestmentAssetResponse.model_validate(asset),
                latest_price=quote.price if quote is not None else None,
                market_value=market_value,
                cost_basis=cost_basis,
                unrealized_gain=unrealized,
                quote_as_of=quote.as_of if quote is not None else None,
            )
        )
    return PortfolioSummaryResponse(
        as_of=datetime.now(UTC),
        assets=summaries,
        total_market_value_by_currency=dict(totals),
    )


@router.post(
    "/economic-indicators",
    response_model=EconomicIndicatorResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_economic_indicator(
    payload: EconomicIndicatorCreate,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> EconomicIndicatorResponse:
    indicator = EconomicIndicator(user_id=user.id, **payload.model_dump())
    session.add(indicator)
    try:
        await session.commit()
        await session.refresh(indicator)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Este indicador já foi registrado para a data informada.") from None
    return EconomicIndicatorResponse.model_validate(indicator)


@router.get("/economic-indicators", response_model=list[EconomicIndicatorResponse])
async def list_economic_indicators(
    indicator_code: str | None = None,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[EconomicIndicatorResponse]:
    query = select(EconomicIndicator).where(EconomicIndicator.user_id == user.id)
    if indicator_code:
        query = query.where(EconomicIndicator.indicator_code == indicator_code)
    indicators = await session.scalars(
        query.order_by(EconomicIndicator.reference_date.desc(), EconomicIndicator.indicator_code)
    )
    return [EconomicIndicatorResponse.model_validate(item) for item in indicators.all()]
