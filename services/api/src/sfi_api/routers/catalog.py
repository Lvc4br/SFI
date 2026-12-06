import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from sfi_api.database import get_session
from sfi_api.dependencies import get_current_user
from sfi_api.models.catalog import CatalogProduct, CatalogProductVariant
from sfi_api.models.user import User
from sfi_api.schemas.catalog import (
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
