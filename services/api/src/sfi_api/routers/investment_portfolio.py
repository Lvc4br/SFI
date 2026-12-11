# ruff: noqa: E501
import calendar
import hashlib
import json
import uuid
from collections import defaultdict
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from sfi_api.database import get_session
from sfi_api.dependencies import get_current_user
from sfi_api.models.debt_goal_patrimony import PatrimonyItem
from sfi_api.models.economic_indicator import EconomicIndicatorObservation
from sfi_api.models.finance import Transaction
from sfi_api.models.investment import InvestmentEvent, InvestmentPosition, InvestmentValuation
from sfi_api.models.investment_quote_observation import InvestmentQuoteObservation
from sfi_api.models.user import User
from sfi_api.schemas.investment import (
    InvestmentCurrencyPerformanceResponse,
    InvestmentEventCreate,
    InvestmentEventResponse,
    InvestmentPerformanceResponse,
    InvestmentPositionCreate,
    InvestmentPositionPerformanceResponse,
    InvestmentPositionResponse,
    InvestmentPriceUpdate,
    InvestmentQuoteObservationResponse,
    InvestmentValuationResponse,
)
from sfi_api.services.investment_performance import (
    CashFlow,
    build_ipca_factors,
    calculate_xirr,
    deflate_cashflows,
)

router = APIRouter(prefix="/wealth/investments", tags=["investment-portfolio"])


MAX_PATRIMONY_VALUE = Decimal("9999999999999999.99")


def _money_amount(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _payload_hash(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _position_response(position: InvestmentPosition) -> InvestmentPositionResponse:
    cost_basis = _money_amount(position.quantity * position.average_cost_unit)
    market_value = _money_amount(position.quantity * position.current_price_unit)
    unrealized_gain = _money_amount(market_value - cost_basis)
    unrealized_return = (
        unrealized_gain / cost_basis * Decimal("100")
        if cost_basis > 0
        else None
    )
    return InvestmentPositionResponse(
        id=position.id,
        patrimony_item_id=position.patrimony_item_id,
        name=position.name,
        symbol=position.symbol,
        asset_type=position.asset_type,
        market=position.market,
        currency=position.currency,
        quantity=position.quantity,
        tracking_start_date=position.tracking_start_date,
        average_cost_unit=position.average_cost_unit,
        current_price_unit=position.current_price_unit,
        price_date=position.price_date,
        price_source=position.price_source,
        price_source_url=position.price_source_url,
        notes=position.notes,
        cost_basis=cost_basis,
        market_value=market_value,
        unrealized_gain=unrealized_gain,
        unrealized_return_percent=unrealized_return,
        created_at=position.created_at,
        updated_at=position.updated_at,
    )


@router.post(
    "",
    response_model=InvestmentPositionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_investment_position(
    payload: InvestmentPositionCreate,
    response: Response,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> InvestmentPositionResponse:
    request_hash = _payload_hash(
        payload.model_dump(mode="json", exclude={"idempotency_key"})
    )
    existing = await session.scalar(
        select(InvestmentPosition).where(
            InvestmentPosition.user_id == user.id,
            InvestmentPosition.idempotency_key == payload.idempotency_key,
        )
    )
    if existing is not None:
        if existing.request_hash != request_hash:
            raise HTTPException(
                status_code=409,
                detail="Chave de idempotência reutilizada com outros dados.",
            )
        response.status_code = status.HTTP_200_OK
        return _position_response(existing)

    if payload.quantity * payload.current_price_unit > MAX_PATRIMONY_VALUE:
        raise HTTPException(status_code=422, detail="O valor total da posição excede o limite patrimonial suportado.")
    if payload.quantity * payload.average_cost_unit > MAX_PATRIMONY_VALUE:
        raise HTTPException(status_code=422, detail="O custo total da posição excede o limite suportado.")

    if payload.patrimony_item_id is None:
        patrimony_item = PatrimonyItem(
            user_id=user.id,
            item_type="asset",
            name=payload.name,
            category="investment",
            current_value=_money_amount(payload.quantity * payload.current_price_unit),
            currency=payload.currency,
            valuation_date=payload.price_date,
            notes=payload.notes,
        )
        session.add(patrimony_item)
        await session.flush()
    else:
        patrimony_item = await session.scalar(
            select(PatrimonyItem)
            .where(
                PatrimonyItem.id == payload.patrimony_item_id,
                PatrimonyItem.user_id == user.id,
            )
            .with_for_update()
        )
        if patrimony_item is None:
            raise HTTPException(status_code=404, detail="Item patrimonial não encontrado.")
        if (
            patrimony_item.item_type != "asset"
            or patrimony_item.category != "investment"
            or patrimony_item.currency != payload.currency
        ):
            raise HTTPException(
                status_code=422,
                detail="Vincule somente um ativo patrimonial da categoria investimento e na mesma moeda.",
            )
        linked = await session.scalar(
            select(InvestmentPosition.id).where(
                InvestmentPosition.user_id == user.id,
                InvestmentPosition.patrimony_item_id == patrimony_item.id,
            )
        )
        if linked is not None:
            raise HTTPException(status_code=409, detail="Este item patrimonial já possui uma posição vinculada.")
        patrimony_item.name = payload.name
        patrimony_item.current_value = _money_amount(payload.quantity * payload.current_price_unit)
        patrimony_item.valuation_date = payload.price_date
        patrimony_item.notes = payload.notes

    position = InvestmentPosition(
        user_id=user.id,
        patrimony_item_id=patrimony_item.id,
        name=payload.name,
        symbol=payload.symbol,
        asset_type=payload.asset_type,
        market=payload.market,
        currency=payload.currency,
        quantity=payload.quantity,
        tracking_start_date=payload.tracking_start_date,
        initial_quantity=payload.quantity,
        initial_average_cost_unit=payload.average_cost_unit,
        average_cost_unit=payload.average_cost_unit,
        current_price_unit=payload.current_price_unit,
        price_date=payload.price_date,
        price_source=payload.price_source,
        price_source_url=str(payload.price_source_url) if payload.price_source_url else None,
        notes=payload.notes,
        idempotency_key=payload.idempotency_key,
        request_hash=request_hash,
    )
    session.add(position)
    await session.flush()
    initial_valuation = InvestmentValuation(
        user_id=user.id,
        position_id=position.id,
        unit_price=payload.current_price_unit,
        price_date=payload.price_date,
        source=payload.price_source,
        source_url=str(payload.price_source_url) if payload.price_source_url else None,
        idempotency_key=f"position:{position.id}",
        request_hash=_payload_hash(
            {
                "position_id": str(position.id),
                "unit_price": str(payload.current_price_unit),
                "price_date": payload.price_date.isoformat(),
                "source": payload.price_source,
                "source_url": str(payload.price_source_url) if payload.price_source_url else None,
            }
        ),
    )
    session.add(initial_valuation)
    try:
        await session.commit()
        await session.refresh(position)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Conflito ao criar a posição de investimento.") from None
    return _position_response(position)


@router.get("", response_model=list[InvestmentPositionResponse])
async def list_investment_positions(
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[InvestmentPositionResponse]:
    positions = await session.scalars(
        select(InvestmentPosition)
        .where(InvestmentPosition.user_id == user.id)
        .order_by(InvestmentPosition.name.asc(), InvestmentPosition.created_at.asc())
    )
    return [_position_response(item) for item in positions.all()]


@router.post(
    "/{position_id}/valuations",
    response_model=InvestmentValuationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def record_investment_valuation(
    position_id: uuid.UUID,
    payload: InvestmentPriceUpdate,
    response: Response,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> InvestmentValuationResponse:
    position = await session.scalar(
        select(InvestmentPosition)
        .where(
            InvestmentPosition.id == position_id,
            InvestmentPosition.user_id == user.id,
        )
        .with_for_update()
    )
    if position is None:
        raise HTTPException(status_code=404, detail="Posição de investimento não encontrada.")

    request_data = payload.model_dump(mode="json", exclude={"idempotency_key"})
    request_data["position_id"] = str(position_id)
    request_hash = _payload_hash(request_data)
    existing = await session.scalar(
        select(InvestmentValuation).where(
            InvestmentValuation.user_id == user.id,
            InvestmentValuation.idempotency_key == payload.idempotency_key,
        )
    )
    if existing is not None:
        if existing.request_hash != request_hash:
            raise HTTPException(
                status_code=409,
                detail="Chave de idempotência reutilizada com outros dados.",
            )
        response.status_code = status.HTTP_200_OK
        return InvestmentValuationResponse.model_validate(existing)

    if position.quantity * payload.unit_price > MAX_PATRIMONY_VALUE:
        raise HTTPException(status_code=422, detail="O valor atualizado excede o limite patrimonial suportado.")

    source_url = str(payload.source_url) if payload.source_url else None
    valuation = InvestmentValuation(
        user_id=user.id,
        position_id=position.id,
        unit_price=payload.unit_price,
        price_date=payload.price_date,
        source=payload.source,
        source_url=source_url,
        idempotency_key=payload.idempotency_key,
        request_hash=request_hash,
    )
    session.add(valuation)
    await session.flush()

    latest = await session.scalar(
        select(InvestmentValuation)
        .where(
            InvestmentValuation.user_id == user.id,
            InvestmentValuation.position_id == position.id,
        )
        .order_by(
            InvestmentValuation.price_date.desc(),
            InvestmentValuation.recorded_at.desc(),
        )
        .limit(1)
    )
    if latest is not None and latest.id == valuation.id:
        position.current_price_unit = latest.unit_price
        position.price_date = latest.price_date
        position.price_source = latest.source
        position.price_source_url = latest.source_url
        position.updated_at = datetime.now(UTC)
        patrimony_item = await session.scalar(
            select(PatrimonyItem)
            .where(
                PatrimonyItem.id == position.patrimony_item_id,
                PatrimonyItem.user_id == user.id,
            )
            .with_for_update()
        )
        if patrimony_item is None:
            raise HTTPException(status_code=409, detail="O vínculo patrimonial da posição não está disponível.")
        patrimony_item.current_value = _money_amount(position.quantity * latest.unit_price)
        patrimony_item.valuation_date = latest.price_date
        patrimony_item.updated_at = datetime.now(UTC)

    try:
        await session.commit()
        await session.refresh(valuation)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Conflito ao registrar a avaliação.") from None
    return InvestmentValuationResponse.model_validate(valuation)


@router.get(
    "/{position_id}/valuations",
    response_model=list[InvestmentValuationResponse],
)
async def list_investment_valuations(
    position_id: uuid.UUID,
    limit: int = 120,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[InvestmentValuationResponse]:
    if not 1 <= limit <= 365:
        raise HTTPException(status_code=422, detail="O limite deve ficar entre 1 e 365.")
    position = await session.scalar(
        select(InvestmentPosition.id).where(
            InvestmentPosition.id == position_id,
            InvestmentPosition.user_id == user.id,
        )
    )
    if position is None:
        raise HTTPException(status_code=404, detail="Posição de investimento não encontrada.")
    rows = await session.scalars(
        select(InvestmentValuation)
        .where(
            InvestmentValuation.position_id == position_id,
            InvestmentValuation.user_id == user.id,
        )
        .order_by(
            InvestmentValuation.price_date.desc(),
            InvestmentValuation.recorded_at.desc(),
        )
        .limit(limit)
    )
    return [InvestmentValuationResponse.model_validate(item) for item in rows.all()]


@router.get(
    "/{position_id}/quote-observations",
    response_model=list[InvestmentQuoteObservationResponse],
)
async def list_investment_quote_observations(
    position_id: uuid.UUID,
    limit: int = 120,
    provider: str | None = None,
    price_kind: str | None = None,
    start_at: datetime | None = None,
    end_at: datetime | None = None,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[InvestmentQuoteObservationResponse]:
    if not 1 <= limit <= 365:
        raise HTTPException(status_code=422, detail="O limite deve ficar entre 1 e 365.")
    if start_at is not None and (start_at.tzinfo is None or start_at.utcoffset() is None):
        raise HTTPException(status_code=422, detail="start_at precisa conter fuso horário.")
    if end_at is not None and (end_at.tzinfo is None or end_at.utcoffset() is None):
        raise HTTPException(status_code=422, detail="end_at precisa conter fuso horário.")
    if start_at is not None and end_at is not None and start_at > end_at:
        raise HTTPException(status_code=422, detail="start_at não pode ser posterior a end_at.")
    if provider is not None and (not provider.strip() or len(provider) > 40):
        raise HTTPException(status_code=422, detail="O provedor informado é inválido.")
    if price_kind is not None and price_kind not in {"real_time", "delayed", "close", "indicative"}:
        raise HTTPException(status_code=422, detail="O tipo de preço informado é inválido.")

    position = await session.scalar(
        select(InvestmentPosition.id).where(
            InvestmentPosition.id == position_id,
            InvestmentPosition.user_id == user.id,
        )
    )
    if position is None:
        raise HTTPException(status_code=404, detail="Posição de investimento não encontrada.")

    filters = [
        InvestmentQuoteObservation.position_id == position_id,
        InvestmentQuoteObservation.user_id == user.id,
    ]
    if provider is not None:
        filters.append(InvestmentQuoteObservation.provider == provider.strip())
    if price_kind is not None:
        filters.append(InvestmentQuoteObservation.price_kind == price_kind)
    if start_at is not None:
        filters.append(InvestmentQuoteObservation.market_timestamp >= start_at.astimezone(UTC))
    if end_at is not None:
        filters.append(InvestmentQuoteObservation.market_timestamp <= end_at.astimezone(UTC))

    rows = await session.scalars(
        select(InvestmentQuoteObservation)
        .where(*filters)
        .order_by(
            InvestmentQuoteObservation.market_timestamp.desc(),
            InvestmentQuoteObservation.collected_at.desc(),
        )
        .limit(limit)
    )
    return [InvestmentQuoteObservationResponse.model_validate(item) for item in rows.all()]


@router.post(
    "/{position_id}/events",
    response_model=InvestmentEventResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_investment_event(
    position_id: uuid.UUID,
    payload: InvestmentEventCreate,
    response: Response,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> InvestmentEventResponse:
    position = await session.scalar(
        select(InvestmentPosition)
        .where(
            InvestmentPosition.id == position_id,
            InvestmentPosition.user_id == user.id,
        )
        .with_for_update()
    )
    if position is None:
        raise HTTPException(status_code=404, detail="Posição de investimento não encontrada.")

    if payload.occurred_at.date() < position.tracking_start_date:
        raise HTTPException(status_code=422, detail="O evento não pode ser anterior ao início do acompanhamento da posição.")

    request_hash = _payload_hash(
        payload.model_dump(mode="json", exclude={"idempotency_key"})
    )
    existing = await session.scalar(
        select(InvestmentEvent).where(
            InvestmentEvent.user_id == user.id,
            InvestmentEvent.idempotency_key == payload.idempotency_key,
        )
    )
    if existing is not None:
        if existing.request_hash != request_hash:
            raise HTTPException(
                status_code=409,
                detail="Chave de idempotência reutilizada com outros dados.",
            )
        response.status_code = status.HTTP_200_OK
        return InvestmentEventResponse.model_validate(existing)

    gross_amount = payload.gross_amount
    if gross_amount is None:
        raise HTTPException(status_code=422, detail="Informe o valor bruto do evento.")
    net_amount = (
        gross_amount + payload.fees + payload.taxes
        if payload.event_type == "purchase"
        else gross_amount - payload.fees - payload.taxes
    )
    if net_amount < 0 or net_amount > MAX_PATRIMONY_VALUE:
        raise HTTPException(status_code=422, detail="O valor líquido do evento está fora do limite suportado.")

    if payload.transaction_id is not None:
        transaction = await session.scalar(
            select(Transaction)
            .where(
                Transaction.id == payload.transaction_id,
                Transaction.user_id == user.id,
            )
            .with_for_update()
        )
        if transaction is None:
            raise HTTPException(status_code=404, detail="Transação financeira vinculada não encontrada.")
        expected_type = "expense" if payload.event_type == "purchase" else "income"
        if (
            transaction.transaction_type != expected_type
            or transaction.currency != position.currency
            or transaction.amount != net_amount
            or transaction.transfer_id is not None
            or transaction.transfer_reversal_id is not None
            or transaction.reversal_of_transaction_id is not None
        ):
            raise HTTPException(
                status_code=422,
                detail="A transação vinculada precisa corresponder ao tipo, moeda e valor líquido do evento.",
            )
        reversed_transaction = await session.scalar(
            select(Transaction.id).where(
                Transaction.user_id == user.id,
                Transaction.reversal_of_transaction_id == transaction.id
            )
        )
        if reversed_transaction is not None:
            raise HTTPException(status_code=422, detail="Não é possível vincular uma transação já estornada.")
        linked_event = await session.scalar(
            select(InvestmentEvent.id).where(
                InvestmentEvent.user_id == user.id,
                InvestmentEvent.transaction_id == transaction.id,
            )
        )
        if linked_event is not None:
            raise HTTPException(status_code=409, detail="Esta transação já está vinculada a outro evento de investimento.")

    realized_gain = None
    if payload.event_type == "purchase":
        if payload.quantity is None:
            raise HTTPException(status_code=422, detail="Compra exige quantidade.")
        old_cost = position.quantity * position.average_cost_unit
        acquisition_cost = net_amount
        new_quantity = position.quantity + payload.quantity
        if new_quantity <= 0:
            raise HTTPException(status_code=422, detail="A quantidade resultante da compra é inválida.")
        position.average_cost_unit = (
            (old_cost + acquisition_cost) / new_quantity
        ).quantize(Decimal("0.00000001"), rounding=ROUND_HALF_UP)
        position.quantity = new_quantity
    elif payload.event_type == "sale":
        if payload.quantity is None:
            raise HTTPException(status_code=422, detail="Venda exige quantidade.")
        if payload.quantity > position.quantity:
            raise HTTPException(status_code=422, detail="A venda excede a quantidade disponível na posição.")
        cost_of_sold = _money_amount(payload.quantity * position.average_cost_unit)
        realized_gain = _money_amount(net_amount - cost_of_sold)
        position.quantity -= payload.quantity

    if payload.event_type in {"purchase", "sale"}:
        position.updated_at = datetime.now(UTC)
        patrimony_item = await session.scalar(
            select(PatrimonyItem)
            .where(
                PatrimonyItem.id == position.patrimony_item_id,
                PatrimonyItem.user_id == user.id,
            )
            .with_for_update()
        )
        if patrimony_item is None:
            raise HTTPException(status_code=409, detail="O vínculo patrimonial da posição não está disponível.")
        patrimony_item.current_value = _money_amount(
            position.quantity * position.current_price_unit
        )
        patrimony_item.updated_at = datetime.now(UTC)

    event = InvestmentEvent(
        user_id=user.id,
        position_id=position.id,
        event_type=payload.event_type,
        quantity=payload.quantity,
        unit_price=payload.unit_price,
        gross_amount=gross_amount,
        fees=payload.fees,
        taxes=payload.taxes,
        net_amount=net_amount,
        realized_gain=realized_gain,
        transaction_id=payload.transaction_id,
        occurred_at=payload.occurred_at,
        source=payload.source,
        notes=payload.notes,
        idempotency_key=payload.idempotency_key,
        request_hash=request_hash,
    )
    session.add(event)
    try:
        await session.commit()
        await session.refresh(event)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Conflito ao registrar o evento de investimento.") from None
    return InvestmentEventResponse.model_validate(event)


@router.get(
    "/{position_id}/events",
    response_model=list[InvestmentEventResponse],
)
async def list_investment_events(
    position_id: uuid.UUID,
    limit: int = 120,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[InvestmentEventResponse]:
    if not 1 <= limit <= 365:
        raise HTTPException(status_code=422, detail="O limite deve ficar entre 1 e 365.")
    position = await session.scalar(
        select(InvestmentPosition.id).where(
            InvestmentPosition.id == position_id,
            InvestmentPosition.user_id == user.id,
        )
    )
    if position is None:
        raise HTTPException(status_code=404, detail="Posição de investimento não encontrada.")
    rows = await session.scalars(
        select(InvestmentEvent)
        .where(
            InvestmentEvent.position_id == position_id,
            InvestmentEvent.user_id == user.id,
        )
        .order_by(
            InvestmentEvent.occurred_at.desc(),
            InvestmentEvent.created_at.desc(),
        )
        .limit(limit)
    )
    return [InvestmentEventResponse.model_validate(item) for item in rows.all()]


MAX_VALUATION_AGE_DAYS = 30


def _month_end(value: date) -> date:
    return date(value.year, value.month, calendar.monthrange(value.year, value.month)[1])


def _position_flows(
    position: InvestmentPosition,
    events: list[InvestmentEvent],
    end_date: date,
) -> tuple[Decimal, list[CashFlow], str, date | None, int | None]:
    quantity = position.initial_quantity
    flows = [
        CashFlow(
            position.tracking_start_date,
            -_money_amount(position.initial_quantity * position.initial_average_cost_unit),
        )
    ]
    for event in events:
        event_date = event.occurred_at.date()
        if event_date < position.tracking_start_date or event_date > end_date:
            continue
        if event.event_type == "purchase":
            if event.quantity is not None:
                quantity += event.quantity
            flows.append(CashFlow(event_date, -event.net_amount))
        elif event.event_type == "sale":
            if event.quantity is not None:
                quantity -= event.quantity
            flows.append(CashFlow(event_date, event.net_amount))
        else:
            flows.append(CashFlow(event_date, event.net_amount))
    if quantity < 0:
        return quantity, flows, "inconsistent_position", None, None
    return quantity, flows, "ready", None, None


def _terminal_value(
    quantity: Decimal,
    valuations: list[InvestmentValuation],
    end_date: date,
) -> tuple[Decimal | None, str, date | None, int | None]:
    if quantity == 0:
        return Decimal("0.00"), "ready", None, None
    valuation = next((item for item in valuations if item.price_date <= end_date), None)
    if valuation is None:
        return None, "no_valuation", None, None
    age_days = (end_date - valuation.price_date).days
    if age_days > MAX_VALUATION_AGE_DAYS:
        return None, "stale_price", valuation.price_date, age_days
    return _money_amount(quantity * valuation.unit_price), "ready", valuation.price_date, age_days


@router.get("/performance", response_model=InvestmentPerformanceResponse)
async def get_investment_performance(
    as_of_date: date | None = None,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> InvestmentPerformanceResponse:
    requested_end = as_of_date or date.today()
    positions_result = await session.scalars(
        select(InvestmentPosition)
        .where(InvestmentPosition.user_id == user.id)
        .order_by(InvestmentPosition.currency, InvestmentPosition.name)
    )
    positions = positions_result.all()
    if not positions:
        return InvestmentPerformanceResponse(
            as_of_date=requested_end,
            real_as_of_date=None,
            positions=[],
            by_currency=[],
        )

    position_ids = [position.id for position in positions]
    events_result = await session.scalars(
        select(InvestmentEvent)
        .where(
            InvestmentEvent.user_id == user.id,
            InvestmentEvent.position_id.in_(position_ids),
            InvestmentEvent.occurred_at <= datetime.combine(
                requested_end, datetime.max.time(), tzinfo=UTC
            ),
        )
        .order_by(InvestmentEvent.occurred_at, InvestmentEvent.created_at)
    )
    events_by_position: dict[uuid.UUID, list[InvestmentEvent]] = defaultdict(list)
    for event in events_result.all():
        events_by_position[event.position_id].append(event)

    valuations_result = await session.scalars(
        select(InvestmentValuation)
        .where(
            InvestmentValuation.user_id == user.id,
            InvestmentValuation.position_id.in_(position_ids),
            InvestmentValuation.price_date <= requested_end,
        )
        .order_by(
            InvestmentValuation.position_id,
            InvestmentValuation.price_date.desc(),
            InvestmentValuation.recorded_at.desc(),
        )
    )
    valuations_by_position: dict[uuid.UUID, list[InvestmentValuation]] = defaultdict(list)
    for valuation in valuations_result.all():
        valuations_by_position[valuation.position_id].append(valuation)

    ipca_result = await session.scalars(
        select(EconomicIndicatorObservation)
        .where(
            EconomicIndicatorObservation.indicator_code == "ipca",
            EconomicIndicatorObservation.observation_date <= requested_end,
        )
        .order_by(EconomicIndicatorObservation.observation_date)
    )
    ipca_rows = ipca_result.all()
    latest_ipca = ipca_rows[-1] if ipca_rows else None
    real_end_date = (
        min(_month_end(latest_ipca.observation_date), requested_end)
        if latest_ipca is not None
        else None
    )
    eligible_real_starts = [
        position.tracking_start_date
        for position in positions
        if position.currency == "BRL" and real_end_date is not None and position.tracking_start_date < real_end_date
    ]
    ipca_factors = None
    ipca_coverage_status = "ipca_incomplete"
    if latest_ipca is not None and real_end_date is not None:
        if not eligible_real_starts:
            ipca_coverage_status = "insufficient_period"
        else:
            earliest_start = min(eligible_real_starts)
            if (earliest_start.year, earliest_start.month) >= (
                real_end_date.year,
                real_end_date.month,
            ):
                ipca_coverage_status = "insufficient_period"
            else:
                ipca_factors = build_ipca_factors(
                    [
                        (row.observation_date, row.value)
                        for row in ipca_rows
                    ],
                    (earliest_start.year, earliest_start.month),
                    (real_end_date.year, real_end_date.month),
                )
                if ipca_factors is not None:
                    ipca_coverage_status = "calculated"

    position_responses: list[InvestmentPositionPerformanceResponse] = []
    currency_data: dict[str, dict] = defaultdict(
        lambda: {
            "nominal_flows": [],
            "nominal_included": 0,
            "nominal_excluded": 0,
            "real_flows": [],
            "real_included": 0,
            "real_excluded": 0,
        }
    )

    for position in positions:
        events = events_by_position.get(position.id, [])
        valuations = valuations_by_position.get(position.id, [])
        nominal_xirr = None
        nominal_status = "ready"
        nominal_valuation_date = None
        nominal_age = None
        nominal_quantity = Decimal("0")
        nominal_flows: list[CashFlow] = []
        if position.tracking_start_date > requested_end:
            nominal_status = "tracking_not_started"
        else:
            nominal_quantity, base_flows, flow_status, _, _ = _position_flows(
                position, events, requested_end
            )
            if flow_status != "ready":
                nominal_status = flow_status
            else:
                terminal, price_status, nominal_valuation_date, nominal_age = _terminal_value(
                    nominal_quantity, valuations, requested_end
                )
                if price_status != "ready":
                    nominal_status = price_status
                else:
                    nominal_flows = list(base_flows)
                    if terminal is not None and terminal > 0:
                        nominal_flows.append(CashFlow(requested_end, terminal))
                    nominal_result = calculate_xirr(nominal_flows)
                    nominal_xirr = nominal_result.rate_percent
                    nominal_status = nominal_result.status
                    data = currency_data[position.currency]
                    data["nominal_flows"].extend(nominal_flows)
                    data["nominal_included"] += 1

        if nominal_status in {"tracking_not_started", "inconsistent_position", "no_valuation", "stale_price"}:
            currency_data[position.currency]["nominal_excluded"] += 1

        real_xirr = None
        real_status = "unsupported_currency" if position.currency != "BRL" else "ipca_incomplete"
        real_valuation_date = None
        if position.currency == "BRL" and real_end_date is None:
            real_status = "ipca_incomplete"
            currency_data[position.currency]["real_excluded"] += 1
        elif position.currency == "BRL" and real_end_date is not None:
            if position.tracking_start_date >= real_end_date:
                real_status = "insufficient_period"
                currency_data[position.currency]["real_excluded"] += 1
            elif ipca_factors is None:
                real_status = ipca_coverage_status
                currency_data[position.currency]["real_excluded"] += 1
            else:
                real_quantity, real_base_flows, flow_status, _, _ = _position_flows(
                    position, events, real_end_date
                )
                if flow_status != "ready":
                    real_status = flow_status
                    currency_data[position.currency]["real_excluded"] += 1
                else:
                    real_terminal, real_price_status, real_valuation_date, _ = _terminal_value(
                        real_quantity, valuations, real_end_date
                    )
                    if real_price_status != "ready":
                        real_status = real_price_status
                        currency_data[position.currency]["real_excluded"] += 1
                    else:
                        real_flows = list(real_base_flows)
                        if real_terminal is not None and real_terminal > 0:
                            real_flows.append(CashFlow(real_end_date, real_terminal))
                        adjusted = deflate_cashflows(real_flows, ipca_factors)
                        if adjusted is None:
                            real_status = "ipca_incomplete"
                            currency_data[position.currency]["real_excluded"] += 1
                        else:
                            real_result = calculate_xirr(adjusted)
                            real_xirr = real_result.rate_percent
                            real_status = real_result.status
                            data = currency_data[position.currency]
                            data["real_flows"].extend(adjusted)
                            data["real_included"] += 1
        elif position.currency != "BRL":
            currency_data[position.currency]["real_excluded"] += 1

        # Reconstruct cost basis and non-price results only from events in the
        # requested historical window.
        historical_cost = (
            position.initial_quantity * position.initial_average_cost_unit
            if position.tracking_start_date <= requested_end
            else Decimal("0")
        )
        historical_quantity = (
            position.initial_quantity
            if position.tracking_start_date <= requested_end
            else Decimal("0")
        )
        realized_gain = Decimal("0.00")
        income_net = Decimal("0.00")
        included_events = 0
        if position.tracking_start_date <= requested_end:
            for event in events:
                event_date = event.occurred_at.date()
                if event_date < position.tracking_start_date or event_date > requested_end:
                    continue
                included_events += 1
                if event.event_type == "purchase":
                    historical_cost += event.net_amount
                    if event.quantity is not None:
                        historical_quantity += event.quantity
                elif event.event_type == "sale":
                    if event.quantity is not None and historical_quantity > 0:
                        sold_cost = historical_cost * event.quantity / historical_quantity
                        historical_cost -= sold_cost
                        historical_quantity -= event.quantity
                    if event.realized_gain is not None:
                        realized_gain += event.realized_gain
                else:
                    income_net += event.net_amount
        cost_basis_remaining = _money_amount(max(historical_cost, Decimal("0")))
        if position.tracking_start_date > requested_end:
            detail_terminal, detail_price_status = None, "tracking_not_started"
        elif nominal_status == "inconsistent_position":
            detail_terminal, detail_price_status = None, "inconsistent_position"
        else:
            detail_terminal, detail_price_status, _, _ = _terminal_value(
                nominal_quantity, valuations, requested_end
            )
        unrealized_gain = (
            _money_amount(detail_terminal - cost_basis_remaining)
            if detail_terminal is not None and detail_price_status == "ready"
            else None
        )

        position_responses.append(
            InvestmentPositionPerformanceResponse(
                position_id=position.id,
                name=position.name,
                currency=position.currency,
                tracking_start_date=position.tracking_start_date,
                quantity_at_end=nominal_quantity,
                valuation_date=nominal_valuation_date,
                price_age_days=nominal_age,
                nominal_xirr_percent=nominal_xirr,
                nominal_status=nominal_status,
                real_xirr_percent=real_xirr,
                real_status=real_status,
                real_valuation_date=real_valuation_date,
                market_value_terminal=detail_terminal if detail_price_status == "ready" else None,
                market_value_status=detail_price_status,
                cost_basis_remaining=cost_basis_remaining,
                unrealized_gain=unrealized_gain,
                realized_gain=_money_amount(realized_gain),
                income_net=_money_amount(income_net),
                event_count=included_events,
            )
        )

    currency_responses: list[InvestmentCurrencyPerformanceResponse] = []
    for currency, data in sorted(currency_data.items()):
        nominal_result = calculate_xirr(data["nominal_flows"])
        nominal_status = nominal_result.status
        if data["nominal_included"] == 0:
            nominal_status = "no_valid_positions"
        elif data["nominal_excluded"] > 0 and nominal_status == "calculated":
            nominal_status = "partial_data"

        real_result = calculate_xirr(data["real_flows"])
        real_status = real_result.status
        if currency != "BRL":
            real_status = "unsupported_currency"
        elif ipca_factors is None:
            real_status = ipca_coverage_status
        elif data["real_included"] == 0:
            real_status = "no_valid_positions"
        elif data["real_excluded"] > 0 and real_status == "calculated":
            real_status = "partial_data"

        currency_responses.append(
            InvestmentCurrencyPerformanceResponse(
                currency=currency,
                nominal_xirr_percent=(
                    nominal_result.rate_percent
                    if nominal_status in {"calculated", "partial_data"}
                    else None
                ),
                nominal_status=nominal_status,
                positions_included=data["nominal_included"],
                positions_excluded=data["nominal_excluded"],
                real_xirr_percent=(
                    real_result.rate_percent
                    if real_status in {"calculated", "partial_data"}
                    else None
                ),
                real_status=real_status,
                real_positions_included=data["real_included"],
                real_positions_excluded=data["real_excluded"],
                real_as_of_date=real_end_date if currency == "BRL" else None,
                ipca_last_observation_date=latest_ipca.observation_date if latest_ipca else None,
                ipca_source_name=latest_ipca.source_name if latest_ipca else None,
                ipca_series_code=latest_ipca.source_series_code if latest_ipca else None,
                ipca_source_url=latest_ipca.source_url if latest_ipca else None,
            )
        )

    return InvestmentPerformanceResponse(
        as_of_date=requested_end,
        real_as_of_date=real_end_date,
        positions=position_responses,
        by_currency=currency_responses,
    )
