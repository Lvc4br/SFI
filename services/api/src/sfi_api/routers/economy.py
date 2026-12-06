from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from sfi_api.dependencies import get_current_user, get_session
from sfi_api.models.economic_indicator import EconomicIndicatorObservation
from sfi_api.models.user import User
from sfi_api.schemas.economy import (
    EconomicIndicatorObservationResponse,
    EconomicIndicatorRefreshResponse,
    EconomicIndicatorResponse,
)
from sfi_api.services.economic_indicators import (
    CACHE_TTL_SECONDS,
    INDICATORS,
    fetch_bcb_series,
    indicator_source_url,
)

router = APIRouter(prefix="/economy", tags=["economy"])


def _definition(code: str):
    definition = INDICATORS.get(code)
    if definition is None:
        raise HTTPException(status_code=404, detail="Indicador econômico não encontrado.")
    return definition


@router.get("/indicators", response_model=list[EconomicIndicatorResponse])
async def list_economic_indicators(
    session: AsyncSession = Depends(get_session),  # noqa: B008
    _user: User = Depends(get_current_user),  # noqa: B008
) -> list[EconomicIndicatorResponse]:
    result: list[EconomicIndicatorResponse] = []
    for definition in INDICATORS.values():
        latest = await session.scalar(
            select(EconomicIndicatorObservation)
            .where(EconomicIndicatorObservation.indicator_code == definition.code)
            .order_by(EconomicIndicatorObservation.observation_date.desc())
            .limit(1)
        )
        result.append(
            EconomicIndicatorResponse(
                code=definition.code,
                name=definition.name,
                description=definition.description,
                unit=definition.unit,
                frequency=definition.frequency,
                source_name=definition.source_name,
                source_series_code=str(definition.sgs_code),
                source_url=(
                    latest.source_url
                    if latest is not None
                    else indicator_source_url(definition, 120)
                ),
                latest=(
                    EconomicIndicatorObservationResponse.model_validate(latest)
                    if latest is not None
                    else None
                ),
            )
        )
    return result


@router.get(
    "/indicators/{code}/series",
    response_model=list[EconomicIndicatorObservationResponse],
)
async def get_economic_indicator_series(
    code: str,
    limit: int = Query(default=120, ge=1, le=500),
    session: AsyncSession = Depends(get_session),  # noqa: B008
    _user: User = Depends(get_current_user),  # noqa: B008
) -> list[EconomicIndicatorObservationResponse]:
    _definition(code)
    rows = await session.scalars(
        select(EconomicIndicatorObservation)
        .where(EconomicIndicatorObservation.indicator_code == code)
        .order_by(EconomicIndicatorObservation.observation_date.desc())
        .limit(limit)
    )
    return [
        EconomicIndicatorObservationResponse.model_validate(row)
        for row in rows.all()
    ]


@router.post(
    "/indicators/{code}/refresh",
    response_model=EconomicIndicatorRefreshResponse,
)
async def refresh_economic_indicator(
    code: str,
    limit: int = Query(default=120, ge=1, le=500),
    session: AsyncSession = Depends(get_session),  # noqa: B008
    _user: User = Depends(get_current_user),  # noqa: B008
) -> EconomicIndicatorRefreshResponse:
    definition = _definition(code)
    now = datetime.now(UTC)
    last_retrieved_at = await session.scalar(
        select(func.max(EconomicIndicatorObservation.retrieved_at)).where(
            EconomicIndicatorObservation.indicator_code == code
        )
    )
    if last_retrieved_at is not None:
        if last_retrieved_at.tzinfo is None:
            last_retrieved_at = last_retrieved_at.replace(tzinfo=UTC)
        if (now - last_retrieved_at).total_seconds() < CACHE_TTL_SECONDS:
            latest = await session.scalar(
                select(EconomicIndicatorObservation)
                .where(EconomicIndicatorObservation.indicator_code == code)
                .order_by(EconomicIndicatorObservation.observation_date.desc())
                .limit(1)
            )
            return EconomicIndicatorRefreshResponse(
                code=code,
                refreshed=False,
                updated_observations=0,
                message="Dados recentes já estão em cache.",
                latest=(
                    EconomicIndicatorObservationResponse.model_validate(latest)
                    if latest is not None
                    else None
                ),
            )

    try:
        observations = await fetch_bcb_series(definition, limit)
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail="Não foi possível consultar a série oficial do Banco Central.",
        ) from exc
    if not observations:
        raise HTTPException(
            status_code=502,
            detail="O Banco Central não retornou observações para este indicador.",
        )

    dates = [observation_date for observation_date, _ in observations]
    existing_rows = await session.scalars(
        select(EconomicIndicatorObservation).where(
            EconomicIndicatorObservation.indicator_code == code,
            EconomicIndicatorObservation.observation_date.in_(dates),
        )
    )
    existing_by_date = {row.observation_date: row for row in existing_rows.all()}
    source_url = indicator_source_url(definition, limit)
    updated_count = 0
    for observation_date, value in observations:
        row = existing_by_date.get(observation_date)
        if row is None:
            row = EconomicIndicatorObservation(
                indicator_code=code,
                observation_date=observation_date,
                value=value,
                source_name=definition.source_name,
                source_series_code=str(definition.sgs_code),
                source_url=source_url,
                retrieved_at=now,
            )
            session.add(row)
        else:
            row.value = value
            row.source_name = definition.source_name
            row.source_series_code = str(definition.sgs_code)
            row.source_url = source_url
            row.retrieved_at = now
        updated_count += 1

    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        latest = await session.scalar(
            select(EconomicIndicatorObservation)
            .where(EconomicIndicatorObservation.indicator_code == code)
            .order_by(EconomicIndicatorObservation.observation_date.desc())
            .limit(1)
        )
        return EconomicIndicatorRefreshResponse(
            code=code,
            refreshed=False,
            updated_observations=0,
            message="A série foi atualizada por outra solicitação concorrente.",
            latest=(
                EconomicIndicatorObservationResponse.model_validate(latest)
                if latest is not None
                else None
            ),
        )

    latest = await session.scalar(
        select(EconomicIndicatorObservation)
        .where(EconomicIndicatorObservation.indicator_code == code)
        .order_by(EconomicIndicatorObservation.observation_date.desc())
        .limit(1)
    )
    return EconomicIndicatorRefreshResponse(
        code=code,
        refreshed=True,
        updated_observations=updated_count,
        message="Série atualizada com dados oficiais do Banco Central.",
        latest=(
            EconomicIndicatorObservationResponse.model_validate(latest)
            if latest is not None
            else None
        ),
    )
