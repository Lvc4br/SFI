import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from sfi_api.database import get_session
from sfi_api.dependencies import get_current_user
from sfi_api.models.investment import InvestmentPosition
from sfi_api.models.investment_instrument_mapping import InvestmentInstrumentMapping
from sfi_api.models.user import User
from sfi_api.schemas.investment_instrument_mapping import (
    InvestmentInstrumentMappingCreate,
    InvestmentInstrumentMappingResponse,
)

router = APIRouter(prefix="/wealth/investments", tags=["investment-instrument-resolution"])


@router.post(
    "/{position_id}/instrument-mappings",
    response_model=InvestmentInstrumentMappingResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_instrument_mapping_candidate(
    position_id: uuid.UUID,
    payload: InvestmentInstrumentMappingCreate,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> InvestmentInstrumentMappingResponse:
    position = await session.scalar(
        select(InvestmentPosition).where(
            InvestmentPosition.id == position_id,
            InvestmentPosition.user_id == user.id,
        )
    )
    if position is None:
        raise HTTPException(status_code=404, detail="Posição de investimento não encontrada.")

    candidate = InvestmentInstrumentMapping(
        user_id=user.id,
        position_id=position.id,
        provider=payload.provider,
        provider_instrument_id=payload.provider_instrument_id,
        symbol=payload.symbol,
        market=payload.market,
        asset_type=payload.asset_type,
        currency=payload.currency,
        match_method=payload.match_method,
        status="candidate",
    )
    session.add(candidate)
    try:
        await session.commit()
        await session.refresh(candidate)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=409,
            detail="Este instrumento do provedor já está vinculado ou cadastrado para esta conta.",
        ) from None
    return InvestmentInstrumentMappingResponse.model_validate(candidate)


@router.get(
    "/{position_id}/instrument-mappings",
    response_model=list[InvestmentInstrumentMappingResponse],
)
async def list_instrument_mapping_candidates(
    position_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[InvestmentInstrumentMappingResponse]:
    position = await session.scalar(
        select(InvestmentPosition.id).where(
            InvestmentPosition.id == position_id,
            InvestmentPosition.user_id == user.id,
        )
    )
    if position is None:
        raise HTTPException(status_code=404, detail="Posição de investimento não encontrada.")
    mappings = await session.scalars(
        select(InvestmentInstrumentMapping)
        .where(
            InvestmentInstrumentMapping.position_id == position_id,
            InvestmentInstrumentMapping.user_id == user.id,
        )
        .order_by(InvestmentInstrumentMapping.created_at.desc())
    )
    return [InvestmentInstrumentMappingResponse.model_validate(item) for item in mappings.all()]


@router.post(
    "/{position_id}/instrument-mappings/{mapping_id}/confirm",
    response_model=InvestmentInstrumentMappingResponse,
)
async def confirm_instrument_mapping(
    position_id: uuid.UUID,
    mapping_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> InvestmentInstrumentMappingResponse:
    mapping = await session.scalar(
        select(InvestmentInstrumentMapping)
        .where(
            InvestmentInstrumentMapping.id == mapping_id,
            InvestmentInstrumentMapping.position_id == position_id,
            InvestmentInstrumentMapping.user_id == user.id,
        )
        .with_for_update()
    )
    if mapping is None:
        raise HTTPException(status_code=404, detail="Candidato de instrumento não encontrado.")
    if mapping.status != "candidate":
        raise HTTPException(status_code=409, detail="Somente candidatos pendentes podem ser confirmados.")

    position = await session.scalar(
        select(InvestmentPosition).where(
            InvestmentPosition.id == position_id,
            InvestmentPosition.user_id == user.id,
        )
    )
    if position is None:
        raise HTTPException(status_code=404, detail="Posição de investimento não encontrada.")

    expected = (
        (position.symbol or "").strip().upper(),
        (position.market or "").strip().casefold(),
        position.asset_type,
        position.currency,
    )
    candidate = (
        mapping.symbol.strip().upper(),
        mapping.market.strip().casefold(),
        mapping.asset_type,
        mapping.currency,
    )
    if not all(expected) or candidate != expected:
        raise HTTPException(
            status_code=422,
            detail="O candidato não corresponde ao símbolo, mercado, classe e moeda da posição.",
        )

    already_confirmed = await session.scalar(
        select(InvestmentInstrumentMapping.id).where(
            InvestmentInstrumentMapping.user_id == user.id,
            InvestmentInstrumentMapping.position_id == position_id,
            InvestmentInstrumentMapping.provider == mapping.provider,
            InvestmentInstrumentMapping.status == "confirmed",
            InvestmentInstrumentMapping.id != mapping.id,
        )
    )
    if already_confirmed is not None:
        raise HTTPException(
            status_code=409,
            detail="Já existe um instrumento confirmado deste provedor para esta posição.",
        )

    mapping.status = "confirmed"
    mapping.confirmed_at = datetime.now(UTC)
    mapping.updated_at = datetime.now(UTC)
    try:
        await session.commit()
        await session.refresh(mapping)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=409,
            detail="Conflito ao confirmar o instrumento. Verifique vínculos existentes.",
        ) from None
    return InvestmentInstrumentMappingResponse.model_validate(mapping)


@router.post(
    "/{position_id}/instrument-mappings/{mapping_id}/reject",
    response_model=InvestmentInstrumentMappingResponse,
)
async def reject_instrument_mapping(
    position_id: uuid.UUID,
    mapping_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> InvestmentInstrumentMappingResponse:
    mapping = await session.scalar(
        select(InvestmentInstrumentMapping)
        .where(
            InvestmentInstrumentMapping.id == mapping_id,
            InvestmentInstrumentMapping.position_id == position_id,
            InvestmentInstrumentMapping.user_id == user.id,
        )
        .with_for_update()
    )
    if mapping is None:
        raise HTTPException(status_code=404, detail="Candidato de instrumento não encontrado.")
    if mapping.status != "candidate":
        raise HTTPException(status_code=409, detail="Somente candidatos pendentes podem ser rejeitados.")
    mapping.status = "rejected"
    mapping.updated_at = datetime.now(UTC)
    await session.commit()
    await session.refresh(mapping)
    return InvestmentInstrumentMappingResponse.model_validate(mapping)
