import hashlib
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from sfi_api.database import get_session
from sfi_api.dependencies import get_current_user
from sfi_api.models.fiscal_document import FiscalDocument, FiscalDocumentItem
from sfi_api.models.fiscal_return import FiscalReturnReview
from sfi_api.models.pantry import (
    PantryLot,
    PantryMovement,
    PantryNotificationPreference,
    PantryOperation,
    PantryProduct,
)
from sfi_api.models.user import User
from sfi_api.schemas.pantry import (
    PantryAdjustmentInput,
    PantryExpiryAlertResponse,
    PantryFiscalConsumeInput,
    PantryFiscalReceiveInput,
    PantryLotResponse,
    PantryMovementResponse,
    PantryNotificationPreferencesInput,
    PantryNotificationPreferencesResponse,
    PantryOperationResponse,
    PantryProductCreate,
    PantryProductResponse,
    PantryRestockEstimateResponse,
    PantryStockInput,
    PantryStockOutput,
    FiscalReturnReviewInput,
    FiscalReturnResolveInput,
    FiscalReturnReviewResponse,
    FiscalReturnCandidateResponse,
)

router = APIRouter(prefix="/pantry", tags=["pantry"])


def _request_hash(operation_type: str, payload: PantryStockInput | PantryStockOutput) -> str:
    fields = [
        operation_type,
        str(payload.quantity),
        str(getattr(payload, "expires_on", None)),
        str(getattr(payload, "lot_code", None)),
        str(getattr(payload, "unit_cost", None)),
        str(payload.note),
        payload.occurred_at.isoformat(),
    ]
    input_unit = getattr(payload, "unit", None)
    if input_unit is not None:
        fields.insert(2, input_unit)
    return hashlib.sha256("|".join(fields).encode()).hexdigest()


async def _owned_product(
    session: AsyncSession, product_id: uuid.UUID, user_id: uuid.UUID, *, lock: bool = False
) -> PantryProduct:
    query = select(PantryProduct).where(
        PantryProduct.id == product_id,
        PantryProduct.user_id == user_id,
        PantryProduct.is_active.is_(True),
    )
    if lock:
        query = query.with_for_update()
    product = await session.scalar(query)
    if product is None:
        raise HTTPException(status_code=404, detail="Produto da despensa não encontrado.")
    return product


def _local_date(request: Request) -> date:
    try:
        timezone = ZoneInfo(request.headers.get("X-Timezone", "UTC"))
    except Exception:
        timezone = ZoneInfo("UTC")
    return datetime.now(timezone).date()

def _convert_quantity(
    product: PantryProduct, quantity: Decimal, input_unit: str | None
) -> tuple[Decimal, str]:
    unit = input_unit or product.base_unit
    groups = {"un": "count", "kg": "mass", "g": "mass", "l": "volume", "ml": "volume"}
    if groups.get(unit) != groups.get(product.base_unit):
        raise HTTPException(
            status_code=422,
            detail="A unidade informada não é compatível com a unidade base do produto.",
        )
    converted = quantity
    if unit == "g" and product.base_unit == "kg":
        converted = quantity / Decimal("1000")
    elif unit == "kg" and product.base_unit == "g":
        converted = quantity * Decimal("1000")
    elif unit == "ml" and product.base_unit == "l":
        converted = quantity / Decimal("1000")
    elif unit == "l" and product.base_unit == "ml":
        converted = quantity * Decimal("1000")
    normalized = converted.quantize(Decimal("0.001"))
    if normalized != converted or normalized <= 0:
        raise HTTPException(
            status_code=422,
            detail="A quantidade convertida precisa caber na precisão de três casas decimais da unidade base.",
        )
    if normalized > Decimal("99999999999.999"):
        raise HTTPException(status_code=422, detail="Quantidade convertida fora do limite.")
    return normalized, unit

async def _product_response(
    session: AsyncSession, product: PantryProduct, local_date: date
) -> PantryProductResponse:
    result = await session.scalars(
        select(PantryLot)
        .where(PantryLot.product_id == product.id, PantryLot.user_id == product.user_id)
        .order_by(PantryLot.expires_on.is_(None), PantryLot.expires_on, PantryLot.created_at)
    )
    lots = list(result.all())
    total = sum((lot.quantity_remaining for lot in lots), Decimal("0"))
    available = sum(
        (
            lot.quantity_remaining
            for lot in lots
            if lot.expires_on is None or lot.expires_on >= local_date
        ),
        Decimal("0"),
    )
    return PantryProductResponse(
        id=product.id,
        name=product.name,
        base_unit=product.base_unit,
        minimum_quantity=product.minimum_quantity,
        location=product.location,
        is_active=product.is_active,
        current_quantity=total,
        available_quantity=available,
        expired_quantity=total - available,
        low_stock=available <= product.minimum_quantity,
        lots=[PantryLotResponse.model_validate(lot) for lot in lots],
        created_at=product.created_at,
    )


async def _operation_response(
    session: AsyncSession, operation: PantryOperation
) -> PantryOperationResponse:
    result = await session.scalars(
        select(PantryMovement)
        .where(
            PantryMovement.operation_id == operation.id,
            PantryMovement.user_id == operation.user_id,
        )
        .order_by(PantryMovement.created_at, PantryMovement.id)
    )
    return PantryOperationResponse(
        id=operation.id,
        product_id=operation.product_id,
        operation_type=operation.operation_type,
        quantity=operation.quantity,
        input_quantity=operation.input_quantity,
        input_unit=operation.input_unit,
        fiscal_document_item_id=operation.fiscal_document_item_id,
        note=operation.note,
        occurred_at=operation.occurred_at,
        movements=[PantryMovementResponse.model_validate(item) for item in result.all()],
    )


async def _existing_operation(
    session: AsyncSession, user_id: uuid.UUID, key: str, request_hash: str
) -> PantryOperation | None:
    operation = await session.scalar(
        select(PantryOperation).where(
            PantryOperation.user_id == user_id,
            PantryOperation.idempotency_key == key,
        )
    )
    if operation is not None and operation.request_hash != request_hash:
        raise HTTPException(
            status_code=409,
            detail="A chave de idempotência já foi usada com dados diferentes.",
        )
    return operation


@router.post("/products", response_model=PantryProductResponse, status_code=status.HTTP_201_CREATED)
async def create_product(
    payload: PantryProductCreate,
    request: Request,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> PantryProductResponse:
    product = PantryProduct(user_id=user.id, **payload.model_dump())
    session.add(product)
    await session.commit()
    await session.refresh(product)
    return await _product_response(session, product, _local_date(request))


@router.get("/products", response_model=list[PantryProductResponse])
async def list_products(
    request: Request,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[PantryProductResponse]:
    result = await session.scalars(
        select(PantryProduct)
        .where(PantryProduct.user_id == user.id, PantryProduct.is_active.is_(True))
        .order_by(PantryProduct.name, PantryProduct.id)
    )
    return [
        await _product_response(session, product, _local_date(request))
        for product in result.all()
    ]


@router.post(
    "/products/{product_id}/stock-in",
    response_model=PantryProductResponse,
)
async def receive_stock(
    product_id: uuid.UUID,
    payload: PantryStockInput,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> PantryProductResponse:
    product = await _owned_product(session, product_id, user.id, lock=True)
    base_quantity, input_unit = _convert_quantity(product, payload.quantity, payload.unit)
    digest = _request_hash("in", payload)
    existing = await _existing_operation(session, user.id, payload.idempotency_key, digest)
    if existing is not None:
        if existing.product_id != product.id or existing.operation_type != "in":
            raise HTTPException(status_code=409, detail="A chave pertence a outra operação.")
        response.status_code = status.HTTP_200_OK
        return await _product_response(session, product, _local_date(request))

    operation = PantryOperation(
        user_id=user.id,
        product_id=product.id,
        operation_type="in",
        idempotency_key=payload.idempotency_key,
        request_hash=digest,
        quantity=base_quantity,
        input_quantity=payload.quantity,
        input_unit=input_unit,
        note=payload.note,
        occurred_at=payload.occurred_at.astimezone(UTC),
    )
    lot = PantryLot(
        user_id=user.id,
        product_id=product.id,
        lot_code=payload.lot_code,
        expires_on=payload.expires_on,
        quantity_remaining=base_quantity,
        unit_cost=payload.unit_cost,
    )
    session.add_all([operation, lot])
    try:
        await session.flush()
        session.add(
            PantryMovement(
                user_id=user.id,
                operation_id=operation.id,
                product_id=product.id,
                lot_id=lot.id,
                quantity_delta=base_quantity,
            )
        )
        await session.commit()
        await session.refresh(product)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Esta operação já foi registrada.") from None
    return await _product_response(session, product, _local_date(request))


@router.post(
    "/products/{product_id}/stock-out",
    response_model=PantryProductResponse,
)
async def consume_stock(
    product_id: uuid.UUID,
    payload: PantryStockOutput,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> PantryProductResponse:
    product = await _owned_product(session, product_id, user.id, lock=True)
    base_quantity, input_unit = _convert_quantity(product, payload.quantity, payload.unit)
    digest = _request_hash("out", payload)
    existing = await _existing_operation(session, user.id, payload.idempotency_key, digest)
    if existing is not None:
        if existing.product_id != product.id or existing.operation_type != "out":
            raise HTTPException(status_code=409, detail="A chave pertence a outra operação.")
        response.status_code = status.HTTP_200_OK
        return await _product_response(session, product, _local_date(request))

    today = _local_date(request)
    result = await session.scalars(
        select(PantryLot)
        .where(
            PantryLot.product_id == product.id,
            PantryLot.user_id == user.id,
            PantryLot.quantity_remaining > 0,
            (PantryLot.expires_on.is_(None) | (PantryLot.expires_on >= today)),
        )
        .order_by(PantryLot.expires_on.is_(None), PantryLot.expires_on, PantryLot.created_at)
        .with_for_update()
    )
    lots = list(result.all())
    available = sum((lot.quantity_remaining for lot in lots), Decimal("0"))
    if available < base_quantity:
        raise HTTPException(
            status_code=409,
            detail="Estoque disponível insuficiente. Lotes vencidos não podem ser consumidos.",
        )

    operation = PantryOperation(
        user_id=user.id,
        product_id=product.id,
        operation_type="out",
        idempotency_key=payload.idempotency_key,
        request_hash=digest,
        quantity=base_quantity,
        input_quantity=payload.quantity,
        input_unit=input_unit,
        note=payload.note,
        occurred_at=payload.occurred_at.astimezone(UTC),
    )
    session.add(operation)
    remaining = base_quantity
    try:
        await session.flush()
        for lot in lots:
            if remaining <= 0:
                break
            consumed = min(lot.quantity_remaining, remaining)
            lot.quantity_remaining -= consumed
            remaining -= consumed
            session.add(
                PantryMovement(
                    user_id=user.id,
                    operation_id=operation.id,
                    product_id=product.id,
                    lot_id=lot.id,
                    quantity_delta=-consumed,
                )
            )
        await session.commit()
        await session.refresh(product)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Esta operação já foi registrada.") from None
    return await _product_response(session, product, _local_date(request))


@router.post(
    "/products/{product_id}/discard-expired",
    response_model=PantryProductResponse,
)
async def discard_expired_stock(
    product_id: uuid.UUID,
    payload: PantryStockOutput,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> PantryProductResponse:
    product = await _owned_product(session, product_id, user.id, lock=True)
    base_quantity, input_unit = _convert_quantity(product, payload.quantity, payload.unit)
    digest = _request_hash("discard", payload)
    existing = await _existing_operation(session, user.id, payload.idempotency_key, digest)
    if existing is not None:
        if existing.product_id != product.id or existing.operation_type != "discard":
            raise HTTPException(status_code=409, detail="A chave pertence a outra operação.")
        response.status_code = status.HTTP_200_OK
        return await _product_response(session, product, _local_date(request))

    today = _local_date(request)
    result = await session.scalars(
        select(PantryLot)
        .where(
            PantryLot.product_id == product.id,
            PantryLot.user_id == user.id,
            PantryLot.quantity_remaining > 0,
            PantryLot.expires_on.is_not(None),
            PantryLot.expires_on < today,
        )
        .order_by(PantryLot.expires_on, PantryLot.created_at)
        .with_for_update()
    )
    lots = list(result.all())
    expired_quantity = sum(
        (lot.quantity_remaining for lot in lots), Decimal("0")
    )
    if expired_quantity < base_quantity:
        raise HTTPException(
            status_code=409,
            detail="A quantidade excede o estoque vencido disponível para descarte.",
        )

    operation = PantryOperation(
        user_id=user.id,
        product_id=product.id,
        operation_type="discard",
        idempotency_key=payload.idempotency_key,
        request_hash=digest,
        quantity=base_quantity,
        input_quantity=payload.quantity,
        input_unit=input_unit,
        note=payload.note,
        occurred_at=payload.occurred_at.astimezone(UTC),
    )
    session.add(operation)
    remaining = base_quantity
    try:
        await session.flush()
        for lot in lots:
            if remaining <= 0:
                break
            discarded = min(lot.quantity_remaining, remaining)
            lot.quantity_remaining -= discarded
            remaining -= discarded
            session.add(
                PantryMovement(
                    user_id=user.id,
                    operation_id=operation.id,
                    product_id=product.id,
                    lot_id=lot.id,
                    quantity_delta=-discarded,
                )
            )
        await session.commit()
        await session.refresh(product)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Esta operação já foi registrada.") from None
    return await _product_response(session, product, _local_date(request))


FISCAL_UNIT_MAP = {
    "UN": "un",
    "UND": "un",
    "UNID": "un",
    "PC": "un",
    "PÇ": "un",
    "KG": "kg",
    "KGS": "kg",
    "G": "g",
    "GR": "g",
    "L": "l",
    "LT": "l",
    "ML": "ml",
    "MLT": "ml",
}


@router.post(
    "/fiscal-items/{item_id}/receive",
    response_model=PantryProductResponse,
)
async def receive_fiscal_item(
    item_id: uuid.UUID,
    payload: PantryFiscalReceiveInput,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> PantryProductResponse:
    item = await session.scalar(
        select(FiscalDocumentItem)
        .where(
            FiscalDocumentItem.id == item_id,
            FiscalDocumentItem.user_id == user.id,
        )
        .with_for_update()
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Item fiscal não encontrado.")
    document = await session.scalar(
        select(FiscalDocument).where(
            FiscalDocument.id == item.document_id,
            FiscalDocument.user_id == user.id,
        )
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Documento fiscal não encontrado.")
    if document.status != "confirmed":
        raise HTTPException(
            status_code=409,
            detail="Confirme a nota fiscal antes de importar itens para o estoque.",
        )
    if document.transaction_type != "expense":
        raise HTTPException(
            status_code=409,
            detail="Somente notas confirmadas como despesa podem gerar entrada no estoque.",
        )

    product = await _owned_product(session, payload.product_id, user.id, lock=True)
    mapped_unit = FISCAL_UNIT_MAP.get((item.unit or "").strip().upper())
    input_unit = payload.unit or mapped_unit
    if input_unit is None:
        raise HTTPException(
            status_code=422,
            detail="A unidade fiscal não é reconhecida; selecione manualmente uma unidade compatível.",
        )
    base_quantity, input_unit = _convert_quantity(product, item.quantity, input_unit)
    occurred_at = payload.occurred_at or document.issue_at
    lot_code = payload.lot_code or f"NF-{document.document_number}-{item.line_number}"
    unit_cost = (item.total_amount / base_quantity).quantize(Decimal("0.0001"))
    if unit_cost > Decimal("99999999999999.9999"):
        raise HTTPException(status_code=422, detail="Custo unitário convertido fora do limite.")

    digest_fields = [
        "fiscal-item",
        str(item.id),
        str(product.id),
        input_unit,
        str(payload.expires_on),
        lot_code,
        occurred_at.isoformat(),
    ]
    digest = hashlib.sha256("|".join(digest_fields).encode()).hexdigest()
    idempotency_key = f"fiscal-item:{item.id}"
    existing = await _existing_operation(
        session, user.id, idempotency_key, digest
    )
    if existing is not None:
        if (
            existing.product_id != product.id
            or existing.fiscal_document_item_id != item.id
        ):
            raise HTTPException(status_code=409, detail="O item fiscal já foi importado para outro produto.")
        response.status_code = status.HTTP_200_OK
        return await _product_response(session, product, _local_date(request))

    operation = PantryOperation(
        user_id=user.id,
        product_id=product.id,
        operation_type="in",
        idempotency_key=idempotency_key,
        request_hash=digest,
        quantity=base_quantity,
        input_quantity=item.quantity,
        input_unit=input_unit,
        fiscal_document_item_id=item.id,
        note=f"Importado da NF-e {document.document_number} · item {item.line_number}",
        occurred_at=occurred_at.astimezone(UTC),
    )
    lot = PantryLot(
        user_id=user.id,
        product_id=product.id,
        lot_code=lot_code,
        expires_on=payload.expires_on,
        quantity_remaining=base_quantity,
        unit_cost=unit_cost,
    )
    session.add(operation)
    session.add(lot)
    try:
        await session.flush()
        session.add(
            PantryMovement(
                user_id=user.id,
                operation_id=operation.id,
                product_id=product.id,
                lot_id=lot.id,
                quantity_delta=base_quantity,
            )
        )
        await session.commit()
        await session.refresh(product)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=409,
            detail="Este item fiscal já foi importado para o estoque.",
        ) from None
    return await _product_response(session, product, _local_date(request))




@router.post(
    "/fiscal-items/{item_id}/consume",
    response_model=PantryProductResponse,
)
async def consume_fiscal_item(
    item_id: uuid.UUID,
    payload: PantryFiscalConsumeInput,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> PantryProductResponse:
    item = await session.scalar(
        select(FiscalDocumentItem)
        .where(
            FiscalDocumentItem.id == item_id,
            FiscalDocumentItem.user_id == user.id,
        )
        .with_for_update()
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Item fiscal não encontrado.")
    document = await session.scalar(
        select(FiscalDocument).where(
            FiscalDocument.id == item.document_id,
            FiscalDocument.user_id == user.id,
        )
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Documento fiscal não encontrado.")
    if document.status != "confirmed":
        raise HTTPException(
            status_code=409,
            detail="Confirme o documento fiscal antes de dar baixa no estoque.",
        )
    if document.transaction_type != "income":
        raise HTTPException(
            status_code=409,
            detail="Somente documentos confirmados como receita podem gerar saída fiscal.",
        )

    product = await _owned_product(session, payload.product_id, user.id, lock=True)
    mapped_unit = FISCAL_UNIT_MAP.get((item.unit or "").strip().upper())
    input_unit = payload.unit or mapped_unit
    if input_unit is None:
        raise HTTPException(
            status_code=422,
            detail="A unidade fiscal não é reconhecida; selecione manualmente uma unidade compatível.",
        )
    base_quantity, input_unit = _convert_quantity(product, item.quantity, input_unit)
    occurred_at = payload.occurred_at or document.issue_at
    digest_fields = [
        "fiscal-item-out",
        str(item.id),
        str(product.id),
        input_unit,
        occurred_at.isoformat(),
    ]
    digest = hashlib.sha256("|".join(digest_fields).encode()).hexdigest()
    idempotency_key = f"fiscal-item:{item.id}"
    existing = await _existing_operation(session, user.id, idempotency_key, digest)
    if existing is not None:
        if (
            existing.product_id != product.id
            or existing.fiscal_document_item_id != item.id
            or existing.operation_type != "out"
        ):
            raise HTTPException(
                status_code=409,
                detail="Este item fiscal já foi associado a outra operação de estoque.",
            )
        response.status_code = status.HTTP_200_OK
        return await _product_response(session, product, _local_date(request))

    today = _local_date(request)
    lots_result = await session.scalars(
        select(PantryLot)
        .where(
            PantryLot.product_id == product.id,
            PantryLot.user_id == user.id,
            PantryLot.quantity_remaining > 0,
            (PantryLot.expires_on.is_(None) | (PantryLot.expires_on >= today)),
        )
        .order_by(
            PantryLot.expires_on.is_(None),
            PantryLot.expires_on,
            PantryLot.created_at,
        )
        .with_for_update()
    )
    lots = list(lots_result.all())
    available = sum((lot.quantity_remaining for lot in lots), Decimal("0"))
    if available < base_quantity:
        raise HTTPException(
            status_code=409,
            detail="Estoque disponível insuficiente para a saída fiscal. Lotes vencidos não podem ser consumidos.",
        )

    operation = PantryOperation(
        user_id=user.id,
        product_id=product.id,
        operation_type="out",
        idempotency_key=idempotency_key,
        request_hash=digest,
        quantity=base_quantity,
        input_quantity=item.quantity,
        input_unit=input_unit,
        fiscal_document_item_id=item.id,
        note=f"Saída fiscal · modelo {document.document_model} · documento {document.document_number} · item {item.line_number}",
        occurred_at=occurred_at.astimezone(UTC),
    )
    session.add(operation)
    remaining = base_quantity
    try:
        await session.flush()
        for lot in lots:
            if remaining <= 0:
                break
            consumed = min(lot.quantity_remaining, remaining)
            lot.quantity_remaining -= consumed
            remaining -= consumed
            session.add(
                PantryMovement(
                    user_id=user.id,
                    operation_id=operation.id,
                    product_id=product.id,
                    lot_id=lot.id,
                    quantity_delta=-consumed,
                )
            )
        await session.commit()
        await session.refresh(product)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=409,
            detail="Este item fiscal já foi utilizado em uma operação de estoque.",
        ) from None
    return await _product_response(session, product, _local_date(request))




async def _fiscal_return_target_lot(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    product: PantryProduct,
    original_operation: PantryOperation,
    lot_mode: str,
    expires_on: date | None,
    expiry_verified: bool,
    lot_code: str | None,
    today: date,
    fallback_lot_code: str,
    quantity: Decimal,
) -> PantryLot:
    if not expiry_verified:
        raise HTTPException(
            status_code=422,
            detail="A validade precisa ser verificada explicitamente antes da reintegração.",
        )
    if expires_on is not None and expires_on < today:
        raise HTTPException(
            status_code=422,
            detail="Um lote com validade vencida não pode voltar ao estoque disponível.",
        )
    movements_result = await session.scalars(
        select(PantryMovement).where(
            PantryMovement.operation_id == original_operation.id,
            PantryMovement.user_id == user_id,
            PantryMovement.quantity_delta < 0,
        )
    )
    source_movements = list(movements_result.all())
    if not source_movements:
        raise HTTPException(
            status_code=409,
            detail="A saída original não possui movimentações de lote rastreáveis.",
        )
    if lot_mode == "original":
        if len(source_movements) != 1:
            raise HTTPException(
                status_code=409,
                detail="A saída consumiu mais de um lote; use um novo lote de retorno.",
            )
        lot = await session.scalar(
            select(PantryLot)
            .where(
                PantryLot.id == source_movements[0].lot_id,
                PantryLot.product_id == product.id,
                PantryLot.user_id == user_id,
            )
            .with_for_update()
        )
        if lot is None:
            raise HTTPException(status_code=409, detail="O lote original não está mais disponível.")
        if lot.expires_on is not None and lot.expires_on < today:
            raise HTTPException(
                status_code=409,
                detail="O lote original está vencido; use um novo lote com validade verificada.",
            )
        lot.quantity_remaining += quantity
        return lot
    lot = PantryLot(
        user_id=user_id,
        product_id=product.id,
        lot_code=(lot_code or fallback_lot_code)[:60],
        expires_on=expires_on,
        quantity_remaining=quantity,
    )
    session.add(lot)
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Não foi possível criar o lote de retorno.") from None
    return lot




@router.get(
    "/fiscal-return-items/{item_id}/candidates",
    response_model=list[FiscalReturnCandidateResponse],
)
async def list_fiscal_return_candidates(
    item_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[FiscalReturnCandidateResponse]:
    return_item = await session.scalar(
        select(FiscalDocumentItem).where(
            FiscalDocumentItem.id == item_id,
            FiscalDocumentItem.user_id == user.id,
        )
    )
    if return_item is None:
        raise HTTPException(status_code=404, detail="Item fiscal não encontrado.")
    return_document = await session.scalar(
        select(FiscalDocument).where(
            FiscalDocument.id == return_item.document_id,
            FiscalDocument.user_id == user.id,
        )
    )
    if (
        return_document is None
        or return_document.purpose_code != "4"
        or return_document.referenced_access_key is None
    ):
        raise HTTPException(status_code=409, detail="O item não pertence a uma devolução fiscal reconhecida.")
    original_document = await session.scalar(
        select(FiscalDocument).where(
            FiscalDocument.user_id == user.id,
            FiscalDocument.access_key == return_document.referenced_access_key,
            FiscalDocument.status == "confirmed",
            FiscalDocument.transaction_type == "income",
        )
    )
    if original_document is None:
        return []
    rows = await session.execute(
        select(FiscalDocumentItem, PantryOperation, PantryProduct)
        .join(
            PantryOperation,
            (PantryOperation.fiscal_document_item_id == FiscalDocumentItem.id)
            & (PantryOperation.user_id == FiscalDocumentItem.user_id),
        )
        .join(
            PantryProduct,
            (PantryProduct.id == PantryOperation.product_id)
            & (PantryProduct.user_id == PantryOperation.user_id),
        )
        .where(
            FiscalDocumentItem.document_id == original_document.id,
            FiscalDocumentItem.user_id == user.id,
            PantryOperation.operation_type == "out",
        )
        .order_by(FiscalDocumentItem.line_number)
    )
    candidates = rows.all()
    if not candidates:
        return []
    operation_ids = [operation.id for _, operation, _ in candidates]
    returned_rows = await session.execute(
        select(
            FiscalReturnReview.original_operation_id,
            func.coalesce(func.sum(FiscalReturnReview.quantity), 0),
        )
        .where(
            FiscalReturnReview.user_id == user.id,
            FiscalReturnReview.original_operation_id.in_(operation_ids),
        )
        .group_by(FiscalReturnReview.original_operation_id)
    )
    returned_by_operation = {
        operation_id: Decimal(quantity or 0)
        for operation_id, quantity in returned_rows.all()
    }
    return [
        FiscalReturnCandidateResponse(
            original_document_item_id=item.id,
            line_number=item.line_number,
            description=item.description,
            product_id=product.id,
            product_name=product.name,
            base_unit=product.base_unit,
            original_quantity=operation.quantity,
            already_returned=returned_by_operation.get(operation.id, Decimal("0")),
            remaining_quantity=max(
                Decimal("0"),
                operation.quantity - returned_by_operation.get(operation.id, Decimal("0")),
            ),
        )
        for item, operation, product in candidates
    ]


@router.get(
    "/fiscal-returns",
    response_model=list[FiscalReturnReviewResponse],
)
async def list_fiscal_return_reviews(
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[FiscalReturnReviewResponse]:
    rows = await session.scalars(
        select(FiscalReturnReview)
        .where(FiscalReturnReview.user_id == user.id)
        .order_by(FiscalReturnReview.reviewed_at.desc())
    )
    return [FiscalReturnReviewResponse.model_validate(row) for row in rows.all()]


@router.post(
    "/fiscal-return-items/{item_id}/review",
    response_model=FiscalReturnReviewResponse,
    status_code=status.HTTP_201_CREATED,
)
async def review_fiscal_return_item(
    item_id: uuid.UUID,
    payload: FiscalReturnReviewInput,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> FiscalReturnReviewResponse:
    item = await session.scalar(
        select(FiscalDocumentItem)
        .where(
            FiscalDocumentItem.id == item_id,
            FiscalDocumentItem.user_id == user.id,
        )
        .with_for_update()
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Item fiscal não encontrado.")
    digest_fields = [
        "fiscal-return-review",
        str(item.id),
        str(payload.original_document_item_id),
        payload.unit,
        payload.decision,
        str(payload.received_at.isoformat()),
        str(payload.lot_mode),
        str(payload.expires_on),
        str(payload.expiry_verified),
        payload.lot_code or "",
        payload.note or "",
    ]
    digest = hashlib.sha256("|".join(digest_fields).encode()).hexdigest()
    existing = await session.scalar(
        select(FiscalReturnReview).where(
            FiscalReturnReview.user_id == user.id,
            FiscalReturnReview.return_document_item_id == item.id,
        )
    )
    if existing is not None:
        if existing.request_hash != digest:
            raise HTTPException(
                status_code=409,
                detail="Este item de devolução já foi revisado com outros dados.",
            )
        response.status_code = status.HTTP_200_OK
        return FiscalReturnReviewResponse.model_validate(existing)

    return_document = await session.scalar(
        select(FiscalDocument).where(
            FiscalDocument.id == item.document_id,
            FiscalDocument.user_id == user.id,
        )
    )
    if (
        return_document is None
        or return_document.purpose_code != "4"
        or return_document.referenced_access_key is None
        or return_document.status != "pending_review"
    ):
        raise HTTPException(
            status_code=409,
            detail="O item precisa pertencer a uma devolução fiscal pendente e reconhecida.",
        )
    original_document = await session.scalar(
        select(FiscalDocument).where(
            FiscalDocument.user_id == user.id,
            FiscalDocument.access_key == return_document.referenced_access_key,
        )
    )
    if (
        original_document is None
        or original_document.status != "confirmed"
        or original_document.transaction_type != "income"
    ):
        raise HTTPException(
            status_code=409,
            detail="A NF-e original precisa existir e estar confirmada como receita.",
        )
    original_item = await session.scalar(
        select(FiscalDocumentItem).where(
            FiscalDocumentItem.id == payload.original_document_item_id,
            FiscalDocumentItem.document_id == original_document.id,
            FiscalDocumentItem.user_id == user.id,
        )
    )
    if original_item is None:
        raise HTTPException(
            status_code=404,
            detail="O item selecionado não pertence à NF-e original referenciada.",
        )
    original_operation = await session.scalar(
        select(PantryOperation)
        .where(
            PantryOperation.user_id == user.id,
            PantryOperation.fiscal_document_item_id == original_item.id,
            PantryOperation.operation_type == "out",
        )
        .with_for_update()
    )
    if original_operation is None:
        raise HTTPException(
            status_code=409,
            detail="O item original não possui uma saída fiscal de estoque concluída.",
        )
    product = await _owned_product(
        session, original_operation.product_id, user.id, lock=True
    )
    base_quantity, input_unit = _convert_quantity(product, item.quantity, payload.unit)
    already_returned = await session.scalar(
        select(func.coalesce(func.sum(FiscalReturnReview.quantity), 0)).where(
            FiscalReturnReview.user_id == user.id,
            FiscalReturnReview.original_operation_id == original_operation.id,
        )
    )
    already_returned = Decimal(already_returned or 0)
    if already_returned + base_quantity > original_operation.quantity:
        raise HTTPException(
            status_code=409,
            detail="A quantidade devolvida excede o saldo ainda elegível da venda original.",
        )

    now = datetime.now(UTC)
    target_lot = None
    if payload.decision == "restocked":
        target_lot = await _fiscal_return_target_lot(
            session,
            user_id=user.id,
            product=product,
            original_operation=original_operation,
            lot_mode=payload.lot_mode or "",
            expires_on=payload.expires_on,
            expiry_verified=payload.expiry_verified,
            lot_code=payload.lot_code,
            today=_local_date(request),
            fallback_lot_code=f"DEV-{return_document.document_number}-{item.line_number}",
            quantity=base_quantity,
        )

    review = FiscalReturnReview(
        user_id=user.id,
        return_document_item_id=item.id,
        original_document_item_id=original_item.id,
        original_operation_id=original_operation.id,
        product_id=product.id,
        target_lot_id=target_lot.id if target_lot is not None else None,
        decision=payload.decision,
        quantity=base_quantity,
        input_quantity=item.quantity,
        input_unit=input_unit,
        idempotency_key=f"fiscal-return-item:{item.id}",
        request_hash=digest,
        resolution_hash=digest if payload.decision != "quarantined" else None,
        review_note=payload.note,
        received_at=payload.received_at.astimezone(UTC),
        reviewed_at=now,
        resolved_at=now if payload.decision != "quarantined" else None,
    )
    session.add(review)
    if target_lot is not None:
        operation = PantryOperation(
            user_id=user.id,
            product_id=product.id,
            operation_type="in",
            idempotency_key=f"fiscal-return-stock:{item.id}",
            request_hash=digest,
            quantity=base_quantity,
            input_quantity=item.quantity,
            input_unit=input_unit,
            note=(
                f"Devolução fiscal · documento {return_document.document_number} "
                f"· item {item.line_number} · origem {original_document.document_number}"
            )[:240],
            occurred_at=payload.received_at.astimezone(UTC),
        )
        session.add(operation)
        try:
            await session.flush()
        except IntegrityError:
            await session.rollback()
            raise HTTPException(status_code=409, detail="A movimentação de retorno já foi registrada.") from None
        session.add(
            PantryMovement(
                user_id=user.id,
                operation_id=operation.id,
                product_id=product.id,
                lot_id=target_lot.id,
                quantity_delta=base_quantity,
            )
        )
    try:
        await session.commit()
        await session.refresh(review)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=409,
            detail="Este item de devolução foi revisado em outra sessão.",
        ) from None
    except HTTPException:
        await session.rollback()
        raise
    return FiscalReturnReviewResponse.model_validate(review)


@router.post(
    "/fiscal-returns/{return_id}/resolve",
    response_model=FiscalReturnReviewResponse,
)
async def resolve_fiscal_return(
    return_id: uuid.UUID,
    payload: FiscalReturnResolveInput,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> FiscalReturnReviewResponse:
    review = await session.scalar(
        select(FiscalReturnReview)
        .where(
            FiscalReturnReview.id == return_id,
            FiscalReturnReview.user_id == user.id,
        )
        .with_for_update()
    )
    if review is None:
        raise HTTPException(status_code=404, detail="Registro de devolução não encontrado.")
    digest_fields = [
        "fiscal-return-resolution",
        str(review.id),
        payload.decision,
        str(payload.lot_mode),
        str(payload.expires_on),
        str(payload.expiry_verified),
        payload.lot_code or "",
        payload.note or "",
    ]
    digest = hashlib.sha256("|".join(digest_fields).encode()).hexdigest()
    if review.decision != "quarantined":
        if review.resolution_hash == digest:
            response.status_code = status.HTTP_200_OK
            return FiscalReturnReviewResponse.model_validate(review)
        raise HTTPException(
            status_code=409,
            detail="Esta devolução já foi resolvida com outra decisão.",
        )
    original_operation = await session.scalar(
        select(PantryOperation)
        .where(
            PantryOperation.id == review.original_operation_id,
            PantryOperation.user_id == user.id,
            PantryOperation.operation_type == "out",
        )
        .with_for_update()
    )
    if original_operation is None:
        raise HTTPException(status_code=409, detail="A saída original não está mais disponível.")
    product = await _owned_product(session, review.product_id, user.id, lock=True)
    now = datetime.now(UTC)
    target_lot = None
    if payload.decision == "restocked":
        return_item = await session.scalar(
            select(FiscalDocumentItem).where(
                FiscalDocumentItem.id == review.return_document_item_id,
                FiscalDocumentItem.user_id == user.id,
            )
        )
        return_document = await session.scalar(
            select(FiscalDocument).where(
                FiscalDocument.id == return_item.document_id,
                FiscalDocument.user_id == user.id,
            )
        )
        target_lot = await _fiscal_return_target_lot(
            session,
            user_id=user.id,
            product=product,
            original_operation=original_operation,
            lot_mode=payload.lot_mode or "",
            expires_on=payload.expires_on,
            expiry_verified=payload.expiry_verified,
            lot_code=payload.lot_code,
            today=_local_date(request),
            fallback_lot_code=f"DEV-{return_document.document_number}-{return_item.line_number}",
            quantity=review.quantity,
        )
        operation = PantryOperation(
            user_id=user.id,
            product_id=product.id,
            operation_type="in",
            idempotency_key=f"fiscal-return-stock:{review.return_document_item_id}",
            request_hash=digest,
            quantity=review.quantity,
            input_quantity=review.input_quantity,
            input_unit=review.input_unit,
            note=(
                f"Devolução fiscal · documento {return_document.document_number} "
                f"· item {return_item.line_number} · retorno de quarentena"
            )[:240],
            occurred_at=review.received_at,
        )
        session.add(operation)
        try:
            await session.flush()
        except IntegrityError:
            await session.rollback()
            raise HTTPException(status_code=409, detail="A movimentação de retorno já foi registrada.") from None
        session.add(
            PantryMovement(
                user_id=user.id,
                operation_id=operation.id,
                product_id=product.id,
                lot_id=target_lot.id,
                quantity_delta=review.quantity,
            )
        )
        review.target_lot_id = target_lot.id
    review.decision = payload.decision
    review.review_note = payload.note or review.review_note
    review.resolution_hash = digest
    review.resolved_at = now
    try:
        await session.commit()
        await session.refresh(review)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=409,
            detail="A devolução foi resolvida em outra sessão.",
        ) from None
    except HTTPException:
        await session.rollback()
        raise
    return FiscalReturnReviewResponse.model_validate(review)


@router.post(
    "/products/{product_id}/adjustments",
    response_model=PantryProductResponse,
)
async def adjust_stock(
    product_id: uuid.UUID,
    payload: PantryAdjustmentInput,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> PantryProductResponse:
    product = await _owned_product(session, product_id, user.id, lock=True)
    base_magnitude, input_unit = _convert_quantity(
        product, abs(payload.quantity_delta), payload.unit
    )
    delta = base_magnitude if payload.quantity_delta > 0 else -base_magnitude
    adjustment_hash_fields = [
        "adjustment",
        str(payload.quantity_delta),
        payload.reason,
        str(payload.lot_id),
        payload.occurred_at.isoformat(),
    ]
    if payload.unit is not None:
        adjustment_hash_fields.insert(2, payload.unit)
    digest = hashlib.sha256("|".join(adjustment_hash_fields).encode()).hexdigest()
    existing = await _existing_operation(session, user.id, payload.idempotency_key, digest)
    if existing is not None:
        if existing.product_id != product.id or existing.operation_type != "adjustment":
            raise HTTPException(status_code=409, detail="A chave pertence a outra operação.")
        response.status_code = status.HTTP_200_OK
        return await _product_response(session, product, _local_date(request))

    operation = PantryOperation(
        user_id=user.id,
        product_id=product.id,
        operation_type="adjustment",
        idempotency_key=payload.idempotency_key,
        request_hash=digest,
        quantity=base_magnitude,
        input_quantity=abs(payload.quantity_delta),
        input_unit=input_unit,
        note=payload.reason,
        occurred_at=payload.occurred_at.astimezone(UTC),
    )
    session.add(operation)
    try:
        await session.flush()
        if delta > 0:
            if payload.lot_id is not None:
                raise HTTPException(
                    status_code=422,
                    detail="Informe um lote somente para ajustes negativos.",
                )
            lot = PantryLot(
                user_id=user.id,
                product_id=product.id,
                lot_code="AJUSTE",
                quantity_remaining=delta,
            )
            session.add(lot)
            await session.flush()
            session.add(
                PantryMovement(
                    user_id=user.id,
                    operation_id=operation.id,
                    product_id=product.id,
                    lot_id=lot.id,
                    quantity_delta=delta,
                )
            )
        else:
            amount = abs(delta)
            if payload.lot_id is not None:
                selected_lot = await session.scalar(
                    select(PantryLot)
                    .where(
                        PantryLot.id == payload.lot_id,
                        PantryLot.product_id == product.id,
                        PantryLot.user_id == user.id,
                        PantryLot.quantity_remaining > 0,
                    )
                    .with_for_update()
                )
                if selected_lot is None:
                    raise HTTPException(status_code=404, detail="Lote não encontrado.")
                lots = [selected_lot]
            else:
                result = await session.scalars(
                    select(PantryLot)
                    .where(
                        PantryLot.product_id == product.id,
                        PantryLot.user_id == user.id,
                        PantryLot.quantity_remaining > 0,
                    )
                    .order_by(
                        PantryLot.expires_on.is_(None),
                        PantryLot.expires_on,
                        PantryLot.created_at,
                    )
                    .with_for_update()
                )
                lots = list(result.all())
            available = sum(
                (lot.quantity_remaining for lot in lots), Decimal("0")
            )
            if available < amount:
                raise HTTPException(
                    status_code=409,
                    detail="O ajuste negativo excede o estoque registrado.",
                )
            remaining = amount
            for lot in lots:
                if remaining <= 0:
                    break
                adjusted = min(lot.quantity_remaining, remaining)
                lot.quantity_remaining -= adjusted
                remaining -= adjusted
                session.add(
                    PantryMovement(
                        user_id=user.id,
                        operation_id=operation.id,
                        product_id=product.id,
                        lot_id=lot.id,
                        quantity_delta=-adjusted,
                    )
                )
        await session.commit()
        await session.refresh(product)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Esta operação já foi registrada.") from None
    except HTTPException:
        await session.rollback()
        raise
    return await _product_response(session, product, _local_date(request))




DEFAULT_NOTIFICATION_PREFERENCES = {
    "low_stock_enabled": True,
    "expiry_enabled": True,
    "restock_enabled": True,
    "expiry_window_days": 30,
    "consumption_window_days": 30,
    "lead_time_days": 7,
    "target_stock_days": 30,
}


async def _notification_preferences(
    session: AsyncSession, user_id: uuid.UUID
) -> PantryNotificationPreferencesResponse:
    row = await session.get(PantryNotificationPreference, user_id)
    if row is None:
        return PantryNotificationPreferencesResponse(**DEFAULT_NOTIFICATION_PREFERENCES)
    return PantryNotificationPreferencesResponse.model_validate(row)


@router.get(
    "/notification-preferences",
    response_model=PantryNotificationPreferencesResponse,
)
async def get_notification_preferences(
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> PantryNotificationPreferencesResponse:
    return await _notification_preferences(session, user.id)


@router.put(
    "/notification-preferences",
    response_model=PantryNotificationPreferencesResponse,
)
async def update_notification_preferences(
    payload: PantryNotificationPreferencesInput,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> PantryNotificationPreferencesResponse:
    row = await session.get(PantryNotificationPreference, user.id)
    if row is None:
        row = PantryNotificationPreference(
            user_id=user.id,
            **payload.model_dump(),
        )
        session.add(row)
    else:
        for key, value in payload.model_dump().items():
            setattr(row, key, value)
    try:
        await session.commit()
        await session.refresh(row)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=409,
            detail="As preferências foram alteradas em outra sessão. Atualize e tente novamente.",
        ) from None
    return PantryNotificationPreferencesResponse.model_validate(row)


@router.get(
    "/restock-estimates",
    response_model=list[PantryRestockEstimateResponse],
)
async def list_restock_estimates(
    request: Request,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[PantryRestockEstimateResponse]:
    preferences = await _notification_preferences(session, user.id)
    today = _local_date(request)
    now = datetime.now(UTC)
    window_start = now - timedelta(days=preferences.consumption_window_days)

    products_result = await session.scalars(
        select(PantryProduct)
        .where(
            PantryProduct.user_id == user.id,
            PantryProduct.is_active.is_(True),
        )
        .order_by(PantryProduct.name, PantryProduct.id)
    )
    products = list(products_result.all())
    if not products:
        return []

    available_rows = await session.execute(
        select(
            PantryLot.product_id,
            func.sum(PantryLot.quantity_remaining),
        )
        .where(
            PantryLot.user_id == user.id,
            PantryLot.quantity_remaining > 0,
            or_(PantryLot.expires_on.is_(None), PantryLot.expires_on >= today),
        )
        .group_by(PantryLot.product_id)
    )
    available_by_product = {
        product_id: quantity or Decimal("0")
        for product_id, quantity in available_rows.all()
    }

    consumption_rows = await session.execute(
        select(
            PantryOperation.product_id,
            func.sum(PantryOperation.quantity),
            func.count(PantryOperation.id),
        )
        .where(
            PantryOperation.user_id == user.id,
            PantryOperation.operation_type == "out",
            PantryOperation.created_at >= window_start,
            PantryOperation.created_at <= now,
        )
        .group_by(PantryOperation.product_id)
    )
    consumption_by_product = {
        product_id: (total or Decimal("0"), int(count))
        for product_id, total, count in consumption_rows.all()
    }

    estimates = []
    for product in products:
        available = available_by_product.get(product.id, Decimal("0"))
        total_consumption, operation_count = consumption_by_product.get(
            product.id, (Decimal("0"), 0)
        )
        observed_days = min(
            preferences.consumption_window_days,
            max(1, (today - product.created_at.date()).days + 1),
        )
        average_daily = (
            total_consumption / Decimal(observed_days)
        ).quantize(Decimal("0.001"))
        days_until_stockout = None
        recommended_quantity = None
        estimate_status = "insufficient_history"
        if average_daily > 0:
            days_until_stockout = (
                available / average_daily
            ).quantize(Decimal("0.1"))
            target_quantity = max(
                average_daily
                * Decimal(
                    preferences.lead_time_days + preferences.target_stock_days
                ),
                product.minimum_quantity,
            )
            recommended_quantity = max(
                Decimal("0"),
                target_quantity - available,
            ).quantize(Decimal("0.001"))
            if (
                days_until_stockout <= preferences.lead_time_days
                or available <= product.minimum_quantity
            ):
                estimate_status = "reorder_now"
            elif days_until_stockout <= (
                preferences.lead_time_days + preferences.target_stock_days
            ):
                estimate_status = "upcoming"
            else:
                estimate_status = "adequate"

        estimates.append(
            PantryRestockEstimateResponse(
                product_id=product.id,
                product_name=product.name,
                base_unit=product.base_unit,
                available_quantity=available,
                minimum_quantity=product.minimum_quantity,
                average_daily_consumption=average_daily,
                consumption_operations=operation_count,
                days_until_stockout=days_until_stockout,
                recommended_quantity=recommended_quantity,
                lead_time_days=preferences.lead_time_days,
                target_stock_days=preferences.target_stock_days,
                status=estimate_status,
            )
        )
    return estimates


@router.get("/alerts", response_model=list[PantryExpiryAlertResponse])
async def list_expiry_alerts(
    request: Request,
    days: int = Query(default=30, ge=1, le=365),
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[PantryExpiryAlertResponse]:
    today = _local_date(request)
    rows = (
        await session.execute(
            select(PantryProduct, PantryLot)
            .join(
                PantryLot,
                (PantryLot.product_id == PantryProduct.id)
                & (PantryLot.user_id == PantryProduct.user_id),
            )
            .where(
                PantryProduct.user_id == user.id,
                PantryProduct.is_active.is_(True),
                PantryLot.quantity_remaining > 0,
                PantryLot.expires_on.is_not(None),
                PantryLot.expires_on <= today + timedelta(days=days),
            )
            .order_by(PantryLot.expires_on, PantryProduct.name, PantryLot.created_at)
        )
    ).all()
    alerts = []
    for product, lot in rows:
        days_until_expiry = (lot.expires_on - today).days
        alerts.append(
            PantryExpiryAlertResponse(
                product_id=product.id,
                product_name=product.name,
                base_unit=product.base_unit,
                lot_id=lot.id,
                lot_code=lot.lot_code,
                expires_on=lot.expires_on,
                quantity_remaining=lot.quantity_remaining,
                days_until_expiry=days_until_expiry,
                status="expired" if days_until_expiry < 0 else "expiring",
            )
        )
    return alerts


@router.get(
    "/products/{product_id}/operations",
    response_model=list[PantryOperationResponse],
)
async def list_product_operations(
    product_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[PantryOperationResponse]:
    await _owned_product(session, product_id, user.id)
    result = await session.scalars(
        select(PantryOperation)
        .where(
            PantryOperation.product_id == product_id,
            PantryOperation.user_id == user.id,
        )
        .order_by(PantryOperation.occurred_at.desc(), PantryOperation.id.desc())
        .limit(100)
    )
    return [await _operation_response(session, item) for item in result.all()]
