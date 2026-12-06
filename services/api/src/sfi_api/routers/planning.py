import uuid
from datetime import UTC, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from sfi_api.database import get_session
from sfi_api.dependencies import get_current_user
from sfi_api.models.catalog import CatalogProductVariant
from sfi_api.models.finance import Account, Category, Transaction
from sfi_api.models.shopping import ShoppingList, ShoppingListItem
from sfi_api.models.user import User
from sfi_api.schemas.planning import (
    ShoppingItemComplete,
    ShoppingItemCreate,
    ShoppingItemResponse,
    ShoppingItemUpdate,
    ShoppingListCreate,
    ShoppingListResponse,
    ShoppingListUpdate,
)

router = APIRouter(prefix="/planning", tags=["planning"])


async def _list_response(
    session: AsyncSession, shopping_list: ShoppingList
) -> ShoppingListResponse:
    result = await session.scalars(
        select(ShoppingListItem)
        .where(
            ShoppingListItem.shopping_list_id == shopping_list.id,
            ShoppingListItem.user_id == shopping_list.user_id,
        )
        .order_by(ShoppingListItem.created_at, ShoppingListItem.id)
    )
    items = list(result.all())
    estimated = sum(
        (
            item.quantity * item.estimated_unit_price
            for item in items
            if item.estimated_unit_price is not None
        ),
        Decimal("0.00"),
    )
    actual = sum(
        (item.actual_total or Decimal("0.00") for item in items if item.is_completed),
        Decimal("0.00"),
    )
    projected = sum(
        (
            item.actual_total
            if item.is_completed and item.actual_total is not None
            else item.quantity * item.estimated_unit_price
            for item in items
            if (item.is_completed and item.actual_total is not None)
            or (not item.is_completed and item.estimated_unit_price is not None)
        ),
        Decimal("0.00"),
    )
    return ShoppingListResponse(
        id=shopping_list.id,
        name=shopping_list.name,
        created_at=shopping_list.created_at,
        estimated_total=estimated.quantize(Decimal("0.01")),
        actual_total=actual.quantize(Decimal("0.01")),
        projected_total=projected.quantize(Decimal("0.01")),
        budget_limit=shopping_list.budget_limit,
        budget_remaining=(
            (shopping_list.budget_limit - projected).quantize(Decimal("0.01"))
            if shopping_list.budget_limit is not None
            else None
        ),
        is_over_budget=(
            shopping_list.budget_limit is not None
            and projected > shopping_list.budget_limit
        ),
        completed_items=sum(1 for item in items if item.is_completed),
        items=[ShoppingItemResponse.model_validate(item) for item in items],
    )


async def _owned_list(
    session: AsyncSession, list_id: uuid.UUID, user_id: uuid.UUID
) -> ShoppingList:
    shopping_list = await session.scalar(
        select(ShoppingList).where(
            ShoppingList.id == list_id,
            ShoppingList.user_id == user_id,
        )
    )
    if shopping_list is None:
        raise HTTPException(status_code=404, detail="Lista de compras não encontrada.")
    return shopping_list


async def _owned_item(
    session: AsyncSession, list_id: uuid.UUID, item_id: uuid.UUID, user_id: uuid.UUID
) -> ShoppingListItem:
    item = await session.scalar(
        select(ShoppingListItem)
        .where(
            ShoppingListItem.id == item_id,
            ShoppingListItem.shopping_list_id == list_id,
            ShoppingListItem.user_id == user_id,
        )
        .with_for_update()
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Item não encontrado nesta lista.")
    return item


async def _validate_catalog_mapping(
    session: AsyncSession,
    user_id: uuid.UUID,
    product_id: uuid.UUID | None,
    variant_id: uuid.UUID | None,
) -> None:
    if product_id is None and variant_id is None:
        return
    if product_id is None or variant_id is None:
        raise HTTPException(
            status_code=422,
            detail="Selecione o produto e a apresentação do catálogo juntos.",
        )
    variant = await session.scalar(
        select(CatalogProductVariant).where(
            CatalogProductVariant.id == variant_id,
            CatalogProductVariant.product_id == product_id,
            CatalogProductVariant.user_id == user_id,
            CatalogProductVariant.is_active.is_(True),
        )
    )
    if variant is None:
        raise HTTPException(
            status_code=422,
            detail="A apresentação selecionada não pertence ao produto do seu catálogo.",
        )


@router.post(
    "/shopping-lists",
    response_model=ShoppingListResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_shopping_list(
    payload: ShoppingListCreate,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> ShoppingListResponse:
    shopping_list = ShoppingList(
        user_id=user.id,
        name=payload.name,
        budget_limit=payload.budget_limit,
    )
    session.add(shopping_list)
    await session.commit()
    await session.refresh(shopping_list)
    return await _list_response(session, shopping_list)


@router.get("/shopping-lists", response_model=list[ShoppingListResponse])
async def list_shopping_lists(
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[ShoppingListResponse]:
    result = await session.scalars(
        select(ShoppingList)
        .where(ShoppingList.user_id == user.id)
        .order_by(ShoppingList.created_at.desc())
    )
    return [await _list_response(session, item) for item in result.all()]


@router.get("/shopping-lists/{list_id}", response_model=ShoppingListResponse)
async def get_shopping_list(
    list_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> ShoppingListResponse:
    shopping_list = await _owned_list(session, list_id, user.id)
    return await _list_response(session, shopping_list)




@router.patch(
    "/shopping-lists/{list_id}",
    response_model=ShoppingListResponse,
)
async def update_shopping_list(
    list_id: uuid.UUID,
    payload: ShoppingListUpdate,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> ShoppingListResponse:
    shopping_list = await _owned_list(session, list_id, user.id)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(shopping_list, key, value)
    await session.commit()
    await session.refresh(shopping_list)
    return await _list_response(session, shopping_list)


@router.delete("/shopping-lists/{list_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_shopping_list(
    list_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> None:
    shopping_list = await _owned_list(session, list_id, user.id)
    items_result = await session.scalars(
        select(ShoppingListItem).where(ShoppingListItem.shopping_list_id == shopping_list.id)
    )
    items = list(items_result.all())
    for item in items:
        if item.expense_transaction_id is not None:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Esta lista contém compras registradas no financeiro "
                    "e não pode ser excluída."
                ),
            )
    for item in items:
        await session.delete(item)
    await session.delete(shopping_list)
    await session.commit()


@router.post(
    "/shopping-lists/{list_id}/items",
    response_model=ShoppingItemResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_shopping_item(
    list_id: uuid.UUID,
    payload: ShoppingItemCreate,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> ShoppingItemResponse:
    await _owned_list(session, list_id, user.id)
    await _validate_catalog_mapping(
        session,
        user.id,
        payload.catalog_product_id,
        payload.catalog_variant_id,
    )
    if payload.category_id is not None:
        category = await session.scalar(
            select(Category).where(
                Category.id == payload.category_id,
                Category.user_id == user.id,
                Category.category_type == "expense",
            )
        )
        if category is None:
            raise HTTPException(
                status_code=422,
                detail="Selecione uma categoria de despesa válida.",
            )
    item = ShoppingListItem(user_id=user.id, shopping_list_id=list_id, **payload.model_dump())
    session.add(item)
    await session.commit()
    await session.refresh(item)
    return ShoppingItemResponse.model_validate(item)


@router.patch(
    "/shopping-lists/{list_id}/items/{item_id}",
    response_model=ShoppingItemResponse,
)
async def update_shopping_item(
    list_id: uuid.UUID,
    item_id: uuid.UUID,
    payload: ShoppingItemUpdate,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> ShoppingItemResponse:
    item = await _owned_item(session, list_id, item_id, user.id)
    if item.is_completed:
        raise HTTPException(status_code=409, detail="Uma compra concluída não pode ser alterada.")
    updates = payload.model_dump(exclude_unset=True)
    await _validate_catalog_mapping(
        session,
        user.id,
        updates.get("catalog_product_id", item.catalog_product_id),
        updates.get("catalog_variant_id", item.catalog_variant_id),
    )
    if "category_id" in updates and updates["category_id"] is not None:
        category = await session.scalar(
            select(Category).where(
                Category.id == updates["category_id"],
                Category.user_id == user.id,
                Category.category_type == "expense",
            )
        )
        if category is None:
            raise HTTPException(
                status_code=422,
                detail="Selecione uma categoria de despesa válida.",
            )
    for key, value in updates.items():
        setattr(item, key, value)
    await session.commit()
    await session.refresh(item)
    return ShoppingItemResponse.model_validate(item)


@router.delete(
    "/shopping-lists/{list_id}/items/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_shopping_item(
    list_id: uuid.UUID,
    item_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> None:
    item = await _owned_item(session, list_id, item_id, user.id)
    if item.expense_transaction_id is not None:
        raise HTTPException(
            status_code=409,
            detail="Este item já gerou uma movimentação e deve permanecer no histórico.",
        )
    await session.delete(item)
    await session.commit()


@router.post(
    "/shopping-lists/{list_id}/items/{item_id}/complete",
    response_model=ShoppingItemResponse,
)
async def complete_shopping_item(
    list_id: uuid.UUID,
    item_id: uuid.UUID,
    payload: ShoppingItemComplete,
    response: Response,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> ShoppingItemResponse:
    item = await _owned_item(session, list_id, item_id, user.id)
    if item.is_completed:
        existing_transaction = await session.scalar(
            select(Transaction).where(
                Transaction.user_id == user.id,
                Transaction.idempotency_key == payload.idempotency_key,
            )
        )
        if (
            existing_transaction is not None
            and existing_transaction.id == item.expense_transaction_id
            and existing_transaction.account_id == payload.account_id
            and existing_transaction.amount == payload.actual_total
            and existing_transaction.transaction_type == "expense"
        ):
            response.status_code = status.HTTP_200_OK
            return ShoppingItemResponse.model_validate(item)
        raise HTTPException(status_code=409, detail="Este item já foi concluído e registrado.")
    account = await session.scalar(
        select(Account).where(Account.id == payload.account_id, Account.user_id == user.id)
    )
    if account is None:
        raise HTTPException(status_code=422, detail="Selecione uma conta válida.")
    transaction = Transaction(
        user_id=user.id,
        account_id=account.id,
        category_id=item.category_id,
        transaction_type="expense",
        amount=payload.actual_total,
        currency=account.currency,
        description=f"Compra: {item.name}"[:160],
        idempotency_key=payload.idempotency_key,
        occurred_at=payload.occurred_at,
    )
    item.actual_total = payload.actual_total
    item.is_completed = True
    item.completed_at = datetime.now(UTC)
    session.add(transaction)
    try:
        await session.flush()
        item.expense_transaction_id = transaction.id
        await session.commit()
        await session.refresh(item)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=409,
            detail="A compra já foi registrada ou a chave de idempotência já foi utilizada.",
        ) from None
    return ShoppingItemResponse.model_validate(item)
