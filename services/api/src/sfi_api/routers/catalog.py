import uuid
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from sfi_api.database import get_session
from sfi_api.dependencies import get_current_user
from sfi_api.models.catalog import (
    CatalogPriceObservation,
    CatalogProduct,
    CatalogProductVariant,
)
from sfi_api.models.user import User
from sfi_api.price_normalization import (
    calculate_normalized_unit_price,
    normalize_package_quantity,
)
from sfi_api.schemas.catalog import (
    CatalogPriceComparisonGroup,
    CatalogPriceComparisonResponse,
    CatalogPriceComparisonVariant,
    CatalogPriceObservationCreate,
    CatalogPriceObservationResponse,
    CatalogPriceSuggestionResponse,
    CatalogProductCreate,
    CatalogProductResponse,
    CatalogProductUpdate,
    CatalogVariantCreate,
    CatalogVariantResponse,
)

router = APIRouter(prefix="/catalog", tags=["catalog"])
async def _owned_product(
    session: AsyncSession, product_id: uuid.UUID, user_id: uuid.UUID
) -> CatalogProduct:
    product = await session.scalar(
        select(CatalogProduct).where(
            CatalogProduct.id == product_id,
            CatalogProduct.user_id == user_id,
        )
    )
    if product is None:
        raise HTTPException(status_code=404, detail="Produto não encontrado.")
    return product


async def _owned_variant(
    session: AsyncSession,
    product_id: uuid.UUID,
    variant_id: uuid.UUID,
    user_id: uuid.UUID,
) -> CatalogProductVariant:
    variant = await session.scalar(
        select(CatalogProductVariant).where(
            CatalogProductVariant.id == variant_id,
            CatalogProductVariant.product_id == product_id,
            CatalogProductVariant.user_id == user_id,
        )
    )
    if variant is None:
        raise HTTPException(status_code=404, detail="Variante não encontrada.")
    return variant


async def _response(
    session: AsyncSession, product: CatalogProduct
) -> CatalogProductResponse:
    result = await session.scalars(
        select(CatalogProductVariant)
        .where(
            CatalogProductVariant.product_id == product.id,
            CatalogProductVariant.user_id == product.user_id,
        )
        .order_by(CatalogProductVariant.variant_name, CatalogProductVariant.id)
    )
    return CatalogProductResponse(
        id=product.id,
        name=product.name,
        brand=product.brand,
        category=product.category,
        barcode=product.barcode,
        notes=product.notes,
        is_active=product.is_active,
        created_at=product.created_at,
        updated_at=product.updated_at,
        variants=[CatalogVariantResponse.model_validate(item) for item in result.all()],
    )


@router.post(
    "/products",
    response_model=CatalogProductResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_product(
    payload: CatalogProductCreate,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> CatalogProductResponse:
    product = CatalogProduct(user_id=user.id, **payload.model_dump())
    session.add(product)
    try:
        await session.commit()
        await session.refresh(product)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=409,
            detail="Este código de barras já está cadastrado no seu catálogo.",
        ) from None
    return await _response(session, product)


@router.get("/products", response_model=list[CatalogProductResponse])
async def list_products(
    q: str | None = Query(default=None, max_length=160),
    include_inactive: bool = False,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[CatalogProductResponse]:
    query = select(CatalogProduct).where(CatalogProduct.user_id == user.id)
    if not include_inactive:
        query = query.where(CatalogProduct.is_active.is_(True))
    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.where(
            or_(
                CatalogProduct.name.ilike(term),
                CatalogProduct.brand.ilike(term),
                CatalogProduct.barcode.ilike(term),
            )
        )
    result = await session.scalars(
        query.order_by(CatalogProduct.name, CatalogProduct.id)
        .limit(limit)
        .offset(offset)
    )
    return [await _response(session, item) for item in result.all()]


@router.get("/products/{product_id}", response_model=CatalogProductResponse)
async def get_product(
    product_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> CatalogProductResponse:
    product = await _owned_product(session, product_id, user.id)
    return await _response(session, product)


@router.patch("/products/{product_id}", response_model=CatalogProductResponse)
async def update_product(
    product_id: uuid.UUID,
    payload: CatalogProductUpdate,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> CatalogProductResponse:
    product = await _owned_product(session, product_id, user.id)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(product, key, value)
    try:
        await session.commit()
        await session.refresh(product)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=409,
            detail="Este código de barras já está cadastrado no seu catálogo.",
        ) from None
    return await _response(session, product)


@router.post(
    "/products/{product_id}/variants",
    response_model=CatalogVariantResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_variant(
    product_id: uuid.UUID,
    payload: CatalogVariantCreate,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> CatalogVariantResponse:
    await _owned_product(session, product_id, user.id)
    variant = CatalogProductVariant(
        user_id=user.id, product_id=product_id, **payload.model_dump()
    )
    session.add(variant)
    try:
        await session.commit()
        await session.refresh(variant)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=409,
            detail="Variante ou código de barras já cadastrado.",
        ) from None
    return CatalogVariantResponse.model_validate(variant)


@router.post(
    "/products/{product_id}/variants/{variant_id}/prices",
    response_model=CatalogPriceObservationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_price_observation(
    product_id: uuid.UUID,
    variant_id: uuid.UUID,
    payload: CatalogPriceObservationCreate,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> CatalogPriceObservationResponse:
    variant = await _owned_variant(session, product_id, variant_id, user.id)
    normalized_quantity, normalized_unit = normalize_package_quantity(
        variant.package_quantity,
        variant.package_unit,
        payload.purchase_quantity,
    )
    normalized_unit_price = calculate_normalized_unit_price(
        payload.total_price,
        normalized_quantity,
    )
    observation = CatalogPriceObservation(
        user_id=user.id,
        product_id=product_id,
        variant_id=variant_id,
        observed_at=payload.observed_at or datetime.now(UTC),
        purchase_quantity=payload.purchase_quantity,
        total_price=payload.total_price,
        normalized_quantity=normalized_quantity,
        normalized_unit=normalized_unit,
        normalized_unit_price=normalized_unit_price,
        note=payload.note,
    )
    session.add(observation)
    try:
        await session.commit()
        await session.refresh(observation)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=409,
            detail="Não foi possível registrar esta observação de preço.",
        ) from None
    return CatalogPriceObservationResponse.model_validate(observation)


@router.get(
    "/products/{product_id}/variants/{variant_id}/prices",
    response_model=list[CatalogPriceObservationResponse],
)
async def list_price_observations(
    product_id: uuid.UUID,
    variant_id: uuid.UUID,
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[CatalogPriceObservationResponse]:
    await _owned_variant(session, product_id, variant_id, user.id)
    result = await session.scalars(
        select(CatalogPriceObservation)
        .where(
            CatalogPriceObservation.user_id == user.id,
            CatalogPriceObservation.product_id == product_id,
            CatalogPriceObservation.variant_id == variant_id,
        )
        .order_by(
            CatalogPriceObservation.observed_at.desc(),
            CatalogPriceObservation.id.desc(),
        )
        .limit(limit)
        .offset(offset)
    )
    return [
        CatalogPriceObservationResponse.model_validate(item)
        for item in result.all()
    ]




@router.get(
    "/products/{product_id}/variants/{variant_id}/price-suggestion",
    response_model=CatalogPriceSuggestionResponse,
)
async def suggest_variant_package_price(
    product_id: uuid.UUID,
    variant_id: uuid.UUID,
    window_days: int = Query(default=90, ge=1, le=365),
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> CatalogPriceSuggestionResponse:
    variant = await _owned_variant(session, product_id, variant_id, user.id)
    cutoff = datetime.now(UTC) - timedelta(days=window_days)
    observations_result = await session.scalars(
        select(CatalogPriceObservation)
        .where(
            CatalogPriceObservation.user_id == user.id,
            CatalogPriceObservation.product_id == product_id,
            CatalogPriceObservation.variant_id == variant_id,
            CatalogPriceObservation.observed_at >= cutoff,
        )
        .order_by(
            CatalogPriceObservation.observed_at.desc(),
            CatalogPriceObservation.id.desc(),
        )
    )
    observations = list(observations_result.all())
    median_package_price = None
    latest_package_price = None
    latest_observed_at = None
    if observations:
        package_quantity, _ = normalize_package_quantity(
            variant.package_quantity,
            variant.package_unit,
            Decimal("1"),
        )
        normalized_prices = sorted(
            item.normalized_unit_price for item in observations
        )
        middle = len(normalized_prices) // 2
        median_unit_price = (
            normalized_prices[middle]
            if len(normalized_prices) % 2
            else (
                normalized_prices[middle - 1] + normalized_prices[middle]
            ) / Decimal("2")
        )
        median_package_price = (
            median_unit_price * package_quantity
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        latest = observations[0]
        latest_package_price = (
            latest.normalized_unit_price * package_quantity
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        latest_observed_at = latest.observed_at

    return CatalogPriceSuggestionResponse(
        product_id=product_id,
        variant_id=variant_id,
        observation_count=len(observations),
        window_days=window_days,
        median_package_price=median_package_price,
        latest_package_price=latest_package_price,
        latest_observed_at=latest_observed_at,
    )


@router.get(
    "/products/{product_id}/price-comparison",
    response_model=CatalogPriceComparisonResponse,
)
async def compare_product_prices(
    product_id: uuid.UUID,
    window_days: int = Query(default=90, ge=1, le=365),
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> CatalogPriceComparisonResponse:
    await _owned_product(session, product_id, user.id)
    variants_result = await session.scalars(
        select(CatalogProductVariant)
        .where(
            CatalogProductVariant.product_id == product_id,
            CatalogProductVariant.user_id == user.id,
            CatalogProductVariant.is_active.is_(True),
        )
        .order_by(CatalogProductVariant.variant_name, CatalogProductVariant.id)
    )
    variants = variants_result.all()
    cutoff = datetime.now(UTC) - timedelta(days=window_days)
    observations_result = await session.scalars(
        select(CatalogPriceObservation)
        .where(
            CatalogPriceObservation.user_id == user.id,
            CatalogPriceObservation.product_id == product_id,
            CatalogPriceObservation.observed_at >= cutoff,
        )
        .order_by(CatalogPriceObservation.observed_at.desc())
    )
    by_variant: dict[uuid.UUID, list[CatalogPriceObservation]] = {}
    for observation in observations_result.all():
        by_variant.setdefault(observation.variant_id, []).append(observation)

    grouped: dict[str, list[CatalogPriceComparisonVariant]] = {}
    for variant in variants:
        unit = normalize_package_quantity(variant.package_quantity, variant.package_unit, Decimal("1"))[1]
        observations = by_variant.get(variant.id, [])
        prices = sorted(item.normalized_unit_price for item in observations)
        median_price = None
        if prices:
            middle = len(prices) // 2
            median_price = (
                prices[middle]
                if len(prices) % 2
                else (prices[middle - 1] + prices[middle]) / Decimal("2")
            )
        latest = observations[0] if observations else None
        grouped.setdefault(unit, []).append(
            CatalogPriceComparisonVariant(
                variant_id=variant.id,
                variant_name=variant.variant_name,
                package_quantity=variant.package_quantity,
                package_unit=variant.package_unit,
                observation_count=len(observations),
                latest_observed_at=latest.observed_at if latest else None,
                latest_total_price=latest.total_price if latest else None,
                latest_unit_price=latest.normalized_unit_price if latest else None,
                median_unit_price=median_price,
            )
        )

    groups = []
    for unit, items in sorted(grouped.items()):
        available = [item.median_unit_price for item in items if item.median_unit_price is not None]
        best = min(available) if available else None
        groups.append(
            CatalogPriceComparisonGroup(
                normalized_unit=unit,
                variants=[
                    item.model_copy(update={"best_value": item.median_unit_price == best and best is not None})
                    for item in items
                ],
            )
        )
    return CatalogPriceComparisonResponse(
        product_id=product_id,
        window_days=window_days,
        groups=groups,
    )
