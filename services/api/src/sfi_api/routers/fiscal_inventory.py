# ruff: noqa: E501
import uuid
from datetime import UTC, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from sfi_api.database import get_session
from sfi_api.dependencies import get_current_user
from sfi_api.fiscal_xml import FiscalXmlError, parse_nfe_xml
from sfi_api.models.fiscal_inventory import (
    FiscalDocument,
    FiscalDocumentItem,
    InventoryMovement,
    InventoryProduct,
)
from sfi_api.models.finance import Account, Transaction
from sfi_api.models.user import User
from sfi_api.schemas.fiscal_inventory import (
    FiscalDocumentItemResponse,
    FiscalDocumentResponse,
    InventoryConsumptionCreate,
    InventoryMovementResponse,
    InventoryProductResponse,
)

router = APIRouter(tags=["fiscal-inventory"])


@router.post(
    "/fiscal/documents/import-xml",
    response_model=FiscalDocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def import_nfe_xml(
    request: Request,
    response: Response,
    account_id: uuid.UUID = Query(),
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> FiscalDocumentResponse:
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 2 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="O XML deve ter no máximo 2 MiB.")
    content = bytes(body)
    try:
        parsed = parse_nfe_xml(content)
    except FiscalXmlError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    existing = await session.scalar(
        select(FiscalDocument).where(
            FiscalDocument.user_id == user.id,
            FiscalDocument.access_key == parsed["access_key"],
        )
    )
    if existing is not None:
        if existing.xml_sha256 != parsed["xml_sha256"]:
            raise HTTPException(status_code=409, detail="A chave de acesso já existe com outro conteúdo XML.")
        response.status_code = status.HTTP_200_OK
        items = await session.scalars(
            select(FiscalDocumentItem)
            .where(FiscalDocumentItem.document_id == existing.id, FiscalDocumentItem.user_id == user.id)
            .order_by(FiscalDocumentItem.item_number)
        )
        return FiscalDocumentResponse(
            **{key: getattr(existing, key) for key in (
                "id", "transaction_id", "access_key", "document_number", "series",
                "issuer_name", "issuer_tax_id", "issued_at", "total_amount", "currency",
                "xml_sha256", "status", "created_at",
            )},
            items=[FiscalDocumentItemResponse.model_validate(item) for item in items.all()],
        )

    account = await session.scalar(
        select(Account).where(Account.id == account_id, Account.user_id == user.id)
    )
    if account is None:
        raise HTTPException(status_code=404, detail="Conta de pagamento não encontrada.")
    if account.account_type == "credit":
        raise HTTPException(status_code=422, detail="Selecione uma conta bancária para registrar a compra da NF-e.")
    if account.currency != parsed["currency"]:
        raise HTTPException(status_code=422, detail="A NF-e está em BRL; a conta selecionada precisa usar BRL.")

    document_id = uuid.uuid4()
    transaction = Transaction(
        user_id=user.id,
        account_id=account.id,
        category_id=None,
        transaction_type="expense",
        amount=parsed["total_amount"],
        currency=parsed["currency"],
        description=f"NF-e {parsed['document_number']} - {parsed['issuer_name']}",
        idempotency_key=f"fiscal-nfe-{parsed['xml_sha256']}",
        occurred_at=parsed["issued_at"],
    )
    session.add(transaction)
    await session.flush()
    document = FiscalDocument(
        id=document_id,
        user_id=user.id,
        transaction_id=transaction.id,
        access_key=parsed["access_key"],
        document_number=parsed["document_number"],
        series=parsed["series"],
        issuer_name=parsed["issuer_name"],
        issuer_tax_id=parsed["issuer_tax_id"],
        issued_at=parsed["issued_at"],
        total_amount=parsed["total_amount"],
        currency=parsed["currency"],
        xml_sha256=parsed["xml_sha256"],
        status="imported",
    )
    session.add(document)
    await session.flush()

    created_items = []
    for item in parsed["items"]:
        normalized_name = " ".join(item["description"].casefold().split())
        product_query = select(InventoryProduct).where(
            InventoryProduct.user_id == user.id,
            InventoryProduct.unit == item["unit"],
        )
        if item["barcode"]:
            product_query = product_query.where(InventoryProduct.barcode == item["barcode"])
        else:
            product_query = product_query.where(InventoryProduct.normalized_name == normalized_name)
        product = await session.scalar(product_query.with_for_update())
        if product is None:
            product = InventoryProduct(
                user_id=user.id,
                name=item["description"],
                normalized_name=normalized_name,
                barcode=item["barcode"],
                unit=item["unit"],
                on_hand_quantity=Decimal("0"),
                average_unit_cost=Decimal("0"),
            )
            session.add(product)
            await session.flush()
        previous_quantity = product.on_hand_quantity
        new_quantity = previous_quantity + item["quantity"]
        item_unit_cost = item["total_price"] / item["quantity"]
        if new_quantity > 0:
            product.average_unit_cost = (
                previous_quantity * product.average_unit_cost
                + item["quantity"] * item_unit_cost
            ) / new_quantity
        product.on_hand_quantity = new_quantity
        product.updated_at = datetime.now(UTC)

        document_item = FiscalDocumentItem(
            user_id=user.id,
            document_id=document.id,
            product_id=product.id,
            **item,
        )
        session.add(document_item)
        await session.flush()
        session.add(
            InventoryMovement(
                user_id=user.id,
                product_id=product.id,
                document_item_id=document_item.id,
                movement_type="purchase",
                quantity=item["quantity"],
                unit_cost=item_unit_cost,
                occurred_at=parsed["issued_at"],
                idempotency_key=f"nfe-item-{document.id.hex}-{item['item_number']}",
            )
        )
        created_items.append(document_item)

    try:
        await session.commit()
        await session.refresh(document)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Conflito ao importar a NF-e; verifique duplicidade.") from None
    return FiscalDocumentResponse(
        **{key: getattr(document, key) for key in (
            "id", "transaction_id", "access_key", "document_number", "series",
            "issuer_name", "issuer_tax_id", "issued_at", "total_amount", "currency",
            "xml_sha256", "status", "created_at",
        )},
        items=[FiscalDocumentItemResponse.model_validate(item) for item in created_items],
    )


@router.get("/fiscal/documents", response_model=list[FiscalDocumentResponse])
async def list_fiscal_documents(
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[FiscalDocumentResponse]:
    documents = await session.scalars(
        select(FiscalDocument).where(FiscalDocument.user_id == user.id).order_by(FiscalDocument.issued_at.desc())
    )
    result = []
    for document in documents.all():
        items = await session.scalars(
            select(FiscalDocumentItem)
            .where(FiscalDocumentItem.document_id == document.id, FiscalDocumentItem.user_id == user.id)
            .order_by(FiscalDocumentItem.item_number)
        )
        result.append(
            FiscalDocumentResponse(
                **{key: getattr(document, key) for key in (
                    "id", "transaction_id", "access_key", "document_number", "series",
                    "issuer_name", "issuer_tax_id", "issued_at", "total_amount", "currency",
                    "xml_sha256", "status", "created_at",
                )},
                items=[FiscalDocumentItemResponse.model_validate(item) for item in items.all()],
            )
        )
    return result


@router.get("/inventory/products", response_model=list[InventoryProductResponse])
async def list_inventory_products(
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[InventoryProductResponse]:
    products = await session.scalars(
        select(InventoryProduct).where(InventoryProduct.user_id == user.id).order_by(InventoryProduct.name)
    )
    return [InventoryProductResponse.model_validate(product) for product in products.all()]



@router.post(
    "/inventory/products/{product_id}/consumption",
    response_model=InventoryMovementResponse,
    status_code=status.HTTP_201_CREATED,
)
async def consume_inventory(
    product_id: uuid.UUID,
    payload: InventoryConsumptionCreate,
    response: Response,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> InventoryMovementResponse:
    product = await session.scalar(
        select(InventoryProduct).where(
            InventoryProduct.id == product_id,
            InventoryProduct.user_id == user.id,
        ).with_for_update()
    )
    if product is None:
        raise HTTPException(status_code=404, detail="Produto não encontrado.")
    existing = await session.scalar(
        select(InventoryMovement).where(
            InventoryMovement.user_id == user.id,
            InventoryMovement.idempotency_key == payload.idempotency_key,
        )
    )
    if existing is not None:
        if (
            existing.product_id != product_id
            or existing.movement_type != "consumption"
            or existing.quantity != payload.quantity
            or existing.occurred_at != payload.occurred_at
        ):
            raise HTTPException(status_code=409, detail="Chave de idempotência reutilizada com outros dados.")
        response.status_code = status.HTTP_200_OK
        return InventoryMovementResponse.model_validate(existing)
    if product.on_hand_quantity < payload.quantity:
        raise HTTPException(status_code=422, detail="Estoque insuficiente para esta saída.")
    movement = InventoryMovement(
        user_id=user.id,
        product_id=product.id,
        document_item_id=None,
        movement_type="consumption",
        quantity=payload.quantity,
        unit_cost=product.average_unit_cost,
        occurred_at=payload.occurred_at,
        idempotency_key=payload.idempotency_key,
    )
    product.on_hand_quantity -= payload.quantity
    product.updated_at = datetime.now(UTC)
    session.add(movement)
    try:
        await session.commit()
        await session.refresh(movement)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Conflito ao registrar a saída de estoque.") from None
    return InventoryMovementResponse.model_validate(movement)
