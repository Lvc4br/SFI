# ruff: noqa: E501
import hashlib
import json
import uuid
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from sfi_api.database import get_session
from sfi_api.dependencies import get_current_user
from sfi_api.models.debt_goal_patrimony import PatrimonyItem
from sfi_api.models.finance import Transaction
from sfi_api.models.investment import InvestmentEvent, InvestmentPosition, InvestmentValuation
from sfi_api.models.user import User
from sfi_api.schemas.investment import (
    InvestmentEventCreate,
    InvestmentEventResponse,
    InvestmentPositionCreate,
    InvestmentPositionResponse,
    InvestmentPriceUpdate,
    InvestmentValuationResponse,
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
