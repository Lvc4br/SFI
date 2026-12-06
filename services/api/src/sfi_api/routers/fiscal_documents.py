import hashlib
import re
import uuid
from datetime import UTC, date, datetime, time
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from defusedxml import ElementTree as SafeET
from defusedxml.common import DefusedXmlException
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from sfi_api.database import get_session
from sfi_api.dependencies import get_current_user
from sfi_api.models.catalog import CatalogPriceObservation, CatalogProductVariant
from sfi_api.models.finance import Account, Category, Transaction
from sfi_api.models.fiscal_document import FiscalDocument, FiscalDocumentItem
from sfi_api.models.pantry import PantryOperation
from sfi_api.models.user import User
from sfi_api.price_normalization import (
    calculate_normalized_unit_price,
    normalize_fiscal_quantity,
)
from sfi_api.schemas.catalog import CatalogPriceObservationResponse
from sfi_api.schemas.fiscal_document import (
    FiscalCatalogPriceMap,
    FiscalDocumentConfirm,
    FiscalDocumentDetail,
    FiscalDocumentItemResponse,
    FiscalDocumentReject,
    FiscalDocumentResponse,
)

router = APIRouter(prefix="/fiscal-documents", tags=["fiscal-documents"])
MAX_XML_BYTES = 2 * 1024 * 1024
MAX_ITEMS = 500


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _child(node, name: str):
    if node is None:
        return None
    return next((item for item in list(node) if _local_name(item.tag) == name), None)


def _text(node, name: str, required: bool = False) -> str | None:
    item = _child(node, name)
    value = item.text.strip() if item is not None and item.text else ""
    if required and not value:
        raise ValueError(f"Campo {name} ausente.")
    return value or None


def _decimal(raw: str | None, *, scale: int, positive: bool = False) -> Decimal:
    if raw is None:
        raise ValueError("Valor decimal ausente.")
    value = Decimal(raw.strip())
    if (
        not value.is_finite()
        or (positive and value <= 0)
        or (not positive and value < 0)
        or value.as_tuple().exponent < -scale
        or value.adjusted() > 15
    ):
        raise ValueError("Valor decimal fora do limite.")
    return value


def _issue_datetime(ide, timezone: ZoneInfo) -> datetime:
    raw = _text(ide, "dhEmi") or _text(ide, "dEmi")
    if not raw:
        raise ValueError("Data de emissão ausente.")
    try:
        if "T" in raw or " " in raw:
            value = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            if value.tzinfo is None or value.utcoffset() is None:
                value = value.replace(tzinfo=timezone)
            return value.astimezone(UTC)
        day = date.fromisoformat(raw)
        return datetime.combine(day, time(12, 0), tzinfo=timezone).astimezone(UTC)
    except ValueError:
        raise ValueError("Data de emissão inválida.") from None


def _tax_id(node) -> str | None:
    raw = _text(node, "CNPJ") or _text(node, "CPF")
    if raw is None:
        return None
    digits = re.sub(r"\D", "", raw)
    if len(digits) not in {11, 14}:
        raise ValueError("CPF/CNPJ inválido no XML.")
    return digits


def _parse_nfe(raw: bytes, timezone: ZoneInfo) -> dict:
    try:
        root = SafeET.fromstring(
            raw,
            forbid_dtd=True,
            forbid_entities=True,
            forbid_external=True,
        )
    except (DefusedXmlException, SafeET.ParseError, ValueError):
        raise ValueError("XML inválido ou contém construções proibidas.") from None

    inf_nfe = next(
        (item for item in root.iter() if _local_name(item.tag) == "infNFe"),
        None,
    )
    if inf_nfe is None:
        raise ValueError("O arquivo não contém uma NF-e reconhecida.")
    access_key = (inf_nfe.attrib.get("Id") or "").removeprefix("NFe")
    if not re.fullmatch(r"\d{44}", access_key):
        raise ValueError("A chave de acesso da NF-e deve conter 44 dígitos.")

    ide = _child(inf_nfe, "ide")
    emit = _child(inf_nfe, "emit")
    dest = _child(inf_nfe, "dest")
    total = _child(inf_nfe, "total")
    icms_total = _child(total, "ICMSTot")
    if ide is None or emit is None or icms_total is None:
        raise ValueError("A NF-e não contém os grupos ide, emit ou total/ICMSTot.")
    model = _text(ide, "mod", required=True)
    purpose_code = _text(ide, "finNFe")
    if purpose_code is not None and purpose_code not in {"1", "2", "3", "4"}:
        raise ValueError("Finalidade da NF-e inválida.")
    referenced_keys = [
        (item.text or "").strip()
        for item in ide.iter()
        if _local_name(item.tag) == "refNFe"
    ]
    referenced_access_key = None
    if purpose_code == "4":
        if len(referenced_keys) != 1 or not re.fullmatch(r"\d{44}", referenced_keys[0]):
            raise ValueError("Devolução deve referenciar exatamente uma NF-e original válida.")
        referenced_access_key = referenced_keys[0]
    if model not in {"55", "65"}:
        raise ValueError("Somente NF-e modelo 55 e NFC-e modelo 65 são aceitas.")
    issuer_name = _text(emit, "xNome", required=True)
    protocol = next((item for item in root.iter() if _local_name(item.tag) == "infProt"), None)
    authorization_status = _text(protocol, "cStat") if protocol is not None else None
    if authorization_status is not None and authorization_status not in {"100", "150"}:
        raise ValueError("A NF-e não possui protocolo de autorização válido.")
    issue_at = _issue_datetime(ide, timezone)
    total_amount = _decimal(_text(icms_total, "vNF", required=True), scale=2, positive=True)
    number = _text(ide, "nNF", required=True)
    series = _text(ide, "serie")

    items = []
    seen_lines: set[int] = set()
    for index, detail in enumerate(
        (item for item in list(inf_nfe) if _local_name(item.tag) == "det"),
        start=1,
    ):
        product = _child(detail, "prod")
        if product is None:
            raise ValueError(f"Item {index}: grupo prod ausente.")
        description = _text(product, "xProd", required=True)
        quantity = _decimal(_text(product, "qCom", required=True), scale=4, positive=True)
        unit_price = _decimal(_text(product, "vUnCom", required=True), scale=10)
        line_total = _decimal(_text(product, "vProd", required=True), scale=2)
        product_code = _text(product, "cProd")
        ncm = _text(product, "NCM")
        cfop = _text(product, "CFOP")
        unit = _text(product, "uCom")
        if (
            (product_code is not None and len(product_code) > 60)
            or (ncm is not None and len(ncm) > 8)
            or (cfop is not None and len(cfop) > 4)
            or (unit is not None and len(unit) > 8)
        ):
            raise ValueError(f"Item {index}: código ou unidade fora do limite.")
        line_number = int(detail.attrib.get("nItem") or index)
        if line_number <= 0 or line_number > MAX_ITEMS or line_number in seen_lines or len(description) > 240:
            raise ValueError(f"Item {index}: identificação inválida.")
        seen_lines.add(line_number)
        items.append({
            "line_number": line_number,
            "product_code": product_code,
            "description": description,
            "ncm": ncm,
            "cfop": cfop,
            "unit": unit,
            "quantity": quantity,
            "unit_price": unit_price,
            "total_amount": line_total,
        })
        if len(items) > MAX_ITEMS:
            raise ValueError(f"A NF-e ultrapassa o limite de {MAX_ITEMS} itens.")

    if not items:
        raise ValueError("A NF-e não contém itens de produto.")
    return {
        "access_key": access_key,
        "document_model": model,
        "authorization_status": authorization_status,
        "purpose_code": purpose_code,
        "referenced_access_key": referenced_access_key,
        "issuer_name": issuer_name[:180],
        "issuer_tax_id": _tax_id(emit),
        "recipient_name": (_text(dest, "xNome") or "")[:180] or None if dest is not None else None,
        "recipient_tax_id": _tax_id(dest) if dest is not None else None,
        "document_number": number[:12],
        "series": series[:4] if series else None,
        "issue_at": issue_at,
        "total_amount": total_amount,
        "items": items,
    }


async def _detail(session: AsyncSession, document: FiscalDocument) -> FiscalDocumentDetail:
    rows = await session.scalars(
        select(FiscalDocumentItem).where(
            FiscalDocumentItem.document_id == document.id,
            FiscalDocumentItem.user_id == document.user_id,
        ).order_by(FiscalDocumentItem.line_number)
    )
    items = rows.all()
    stock_in_ids: set[uuid.UUID] = set()
    stock_out_ids: set[uuid.UUID] = set()
    if items:
        stock_rows = await session.execute(
            select(
                PantryOperation.fiscal_document_item_id,
                PantryOperation.operation_type,
            ).where(
                PantryOperation.user_id == document.user_id,
                PantryOperation.fiscal_document_item_id.in_([item.id for item in items]),
            )
        )
        for item_id, operation_type in stock_rows.all():
            if item_id is None:
                continue
            if operation_type == "in":
                stock_in_ids.add(item_id)
            elif operation_type == "out":
                stock_out_ids.add(item_id)
    data = FiscalDocumentResponse.model_validate(document).model_dump()
    item_data = []
    for item in items:
        row = FiscalDocumentItemResponse.model_validate(item).model_dump()
        row["stock_imported"] = item.id in stock_in_ids
        row["stock_consumed"] = item.id in stock_out_ids
        item_data.append(row)
    price_recorded_ids: set[uuid.UUID] = set()
    if items:
        price_rows = await session.scalars(
            select(CatalogPriceObservation.fiscal_document_item_id).where(
                CatalogPriceObservation.user_id == document.user_id,
                CatalogPriceObservation.source_type == "fiscal",
                CatalogPriceObservation.fiscal_document_item_id.in_(
                    [item.id for item in items]
                ),
            )
        )
        price_recorded_ids = {
            item_id for item_id in price_rows.all() if item_id is not None
        }
    for row in item_data:
        row["price_recorded"] = row["id"] in price_recorded_ids
    data["items"] = item_data
    return FiscalDocumentDetail.model_validate(data)


@router.post("/nfe", response_model=FiscalDocumentDetail, status_code=status.HTTP_201_CREATED)
async def upload_nfe(
    request: Request,
    response: Response,
    file_name: str = Query(default="nfe.xml", min_length=1, max_length=180),
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> FiscalDocumentDetail:
    raw = await request.body()
    if not raw or len(raw) > MAX_XML_BYTES:
        raise HTTPException(status_code=413, detail="O XML deve ter até 2 MiB.")
    try:
        xml_content = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(status_code=422, detail="O XML precisa estar codificado em UTF-8.") from None
    normalized_name = file_name.strip()
    if not normalized_name:
        raise HTTPException(status_code=422, detail="Informe o nome do arquivo.")
    timezone_name = request.headers.get("X-Timezone", "UTC")
    try:
        timezone = ZoneInfo(timezone_name)
    except Exception:
        raise HTTPException(status_code=422, detail="Fuso horário inválido.") from None
    try:
        parsed = _parse_nfe(raw, timezone)
    except (ValueError, InvalidOperation):
        raise HTTPException(status_code=422, detail="Não foi possível validar os dados da NF-e.") from None

    digest = hashlib.sha256(raw).hexdigest()
    existing = await session.scalar(
        select(FiscalDocument).where(
            FiscalDocument.user_id == user.id,
            FiscalDocument.access_key == parsed["access_key"],
        )
    )
    if existing is not None:
        if existing.xml_sha256 != digest:
            raise HTTPException(status_code=409, detail="A chave de acesso já existe com outro conteúdo.")
        response.status_code = status.HTTP_200_OK
        return await _detail(session, existing)
    existing_hash = await session.scalar(
        select(FiscalDocument).where(
            FiscalDocument.user_id == user.id,
            FiscalDocument.xml_sha256 == digest,
        )
    )
    if existing_hash is not None:
        response.status_code = status.HTTP_200_OK
        return await _detail(session, existing_hash)

    document = FiscalDocument(
        user_id=user.id,
        access_key=parsed["access_key"],
        document_model=parsed["document_model"],
        authorization_status=parsed["authorization_status"],
        purpose_code=parsed["purpose_code"],
        referenced_access_key=parsed["referenced_access_key"],
        xml_sha256=digest,
        file_name=normalized_name[:180],
        raw_xml=xml_content,
        issuer_name=parsed["issuer_name"],
        issuer_tax_id=parsed["issuer_tax_id"],
        recipient_name=parsed["recipient_name"],
        recipient_tax_id=parsed["recipient_tax_id"],
        document_number=parsed["document_number"],
        series=parsed["series"],
        issue_at=parsed["issue_at"],
        total_amount=parsed["total_amount"],
        currency="BRL",
        status="pending_review",
    )
    session.add(document)
    await session.flush()
    session.add_all([
        FiscalDocumentItem(user_id=user.id, document_id=document.id, **item)
        for item in parsed["items"]
    ])
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Esta NF-e foi importada em paralelo. Atualize a lista.") from None
    await session.refresh(document)
    return await _detail(session, document)


@router.get("", response_model=list[FiscalDocumentResponse])
async def list_fiscal_documents(
    document_status: str = Query(default="all", alias="status", pattern="^(all|pending_review|confirmed|rejected)$"),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[FiscalDocumentResponse]:
    query = select(FiscalDocument).where(FiscalDocument.user_id == user.id)
    if document_status != "all":
        query = query.where(FiscalDocument.status == document_status)
    rows = await session.scalars(
        query.order_by(FiscalDocument.created_at.desc()).limit(limit).offset(offset)
    )
    return [FiscalDocumentResponse.model_validate(row) for row in rows.all()]


@router.get("/{document_id}", response_model=FiscalDocumentDetail)
async def get_fiscal_document(
    document_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> FiscalDocumentDetail:
    document = await session.scalar(select(FiscalDocument).where(
        FiscalDocument.id == document_id,
        FiscalDocument.user_id == user.id,
    ))
    if document is None:
        raise HTTPException(status_code=404, detail="Documento fiscal não encontrado.")
    return await _detail(session, document)


@router.post("/{document_id}/confirm", response_model=FiscalDocumentDetail)
async def confirm_fiscal_document(
    document_id: uuid.UUID,
    payload: FiscalDocumentConfirm,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> FiscalDocumentDetail:
    document = await session.scalar(select(FiscalDocument).where(
        FiscalDocument.id == document_id,
        FiscalDocument.user_id == user.id,
    ).with_for_update())
    if document is None:
        raise HTTPException(status_code=404, detail="Documento fiscal não encontrado.")
    description = (payload.description or f"NF-e {document.document_number} - {document.issuer_name}").strip()
    if not description:
        raise HTTPException(status_code=422, detail="Informe uma descrição válida.")
    description = description[:160]
    if document.purpose_code == "4":
        raise HTTPException(status_code=409, detail="Documento de devolução exige o fluxo específico de devoluções; não pode gerar receita ou despesa comum.")
    if document.status == "confirmed":
        existing = await session.scalar(select(Transaction).where(
            Transaction.id == document.transaction_id,
            Transaction.user_id == user.id,
        ))
        if existing is not None and (
            existing.account_id == payload.account_id
            and existing.category_id == payload.category_id
            and existing.transaction_type == payload.transaction_type
            and existing.description == description
        ):
            return await _detail(session, document)
        raise HTTPException(status_code=409, detail="A NF-e já foi confirmada com outros dados.")
    if document.status != "pending_review":
        raise HTTPException(status_code=409, detail="Somente documentos pendentes podem ser confirmados.")

    account = await session.scalar(select(Account).where(
        Account.id == payload.account_id,
        Account.user_id == user.id,
    ))
    if account is None:
        raise HTTPException(status_code=404, detail="Conta não encontrada.")
    if account.account_type == "credit":
        raise HTTPException(status_code=422, detail="Use o módulo de cartões para compras no crédito.")
    if account.currency != document.currency:
        raise HTTPException(status_code=422, detail="A moeda da conta precisa corresponder à NF-e.")
    if payload.category_id is not None:
        category = await session.scalar(select(Category).where(
            Category.id == payload.category_id,
            Category.user_id == user.id,
        ))
        if category is None:
            raise HTTPException(status_code=404, detail="Categoria não encontrada.")
        if category.category_type != payload.transaction_type:
            raise HTTPException(status_code=422, detail="O tipo da categoria não corresponde ao lançamento.")

    transaction = Transaction(
        user_id=user.id,
        account_id=account.id,
        category_id=payload.category_id,
        transaction_type=payload.transaction_type,
        amount=document.total_amount,
        currency=document.currency,
        description=description,
        occurred_at=document.issue_at,
        idempotency_key=f"fiscal-document:{document.id}",
    )
    session.add(transaction)
    await session.flush()
    document.status = "confirmed"
    document.transaction_id = transaction.id
    document.transaction_type = payload.transaction_type
    document.confirmed_at = datetime.now(UTC)
    document.updated_at = datetime.now(UTC)
    await session.commit()
    await session.refresh(document)
    return await _detail(session, document)


@router.post("/{document_id}/reject", response_model=FiscalDocumentDetail)
async def reject_fiscal_document(
    document_id: uuid.UUID,
    payload: FiscalDocumentReject,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> FiscalDocumentDetail:
    document = await session.scalar(select(FiscalDocument).where(
        FiscalDocument.id == document_id,
        FiscalDocument.user_id == user.id,
    ).with_for_update())
    if document is None:
        raise HTTPException(status_code=404, detail="Documento fiscal não encontrado.")
    reason = payload.reason.strip()
    if not reason:
        raise HTTPException(status_code=422, detail="Informe o motivo da rejeição.")
    if document.status == "rejected":
        if document.review_note == reason:
            return await _detail(session, document)
        raise HTTPException(status_code=409, detail="A NF-e já foi rejeitada com outro motivo.")
    if document.status != "pending_review":
        raise HTTPException(status_code=409, detail="Uma NF-e confirmada não pode ser rejeitada.")
    document.status = "rejected"
    document.review_note = reason[:500]
    document.updated_at = datetime.now(UTC)
    await session.commit()
    await session.refresh(document)
    return await _detail(session, document)



@router.post(
    "/{document_id}/items/{item_id}/catalog-price",
    response_model=CatalogPriceObservationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def map_fiscal_item_price(
    document_id: uuid.UUID,
    item_id: uuid.UUID,
    payload: FiscalCatalogPriceMap,
    response: Response,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> CatalogPriceObservationResponse:
    document = await session.scalar(
        select(FiscalDocument)
        .where(
            FiscalDocument.id == document_id,
            FiscalDocument.user_id == user.id,
        )
        .with_for_update()
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Documento fiscal não encontrado.")
    if document.status != "confirmed" or document.transaction_type != "expense":
        raise HTTPException(
            status_code=409,
            detail="Somente itens de notas confirmadas como despesa podem gerar histórico de preço.",
        )

    item = await session.scalar(
        select(FiscalDocumentItem).where(
            FiscalDocumentItem.id == item_id,
            FiscalDocumentItem.document_id == document.id,
            FiscalDocumentItem.user_id == user.id,
        )
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Item fiscal não encontrado neste documento.")

    existing = await session.scalar(
        select(CatalogPriceObservation).where(
            CatalogPriceObservation.user_id == user.id,
            CatalogPriceObservation.fiscal_document_item_id == item.id,
        )
    )
    if existing is not None:
        if (
            existing.product_id == payload.product_id
            and existing.variant_id == payload.variant_id
        ):
            response.status_code = status.HTTP_200_OK
            return CatalogPriceObservationResponse.model_validate(existing)
        raise HTTPException(
            status_code=409,
            detail="Este item fiscal já foi associado a outra apresentação.",
        )

    variant = await session.scalar(
        select(CatalogProductVariant).where(
            CatalogProductVariant.id == payload.variant_id,
            CatalogProductVariant.product_id == payload.product_id,
            CatalogProductVariant.user_id == user.id,
        )
    )
    if variant is None:
        raise HTTPException(status_code=404, detail="Produto ou variante não encontrada.")
    if item.total_amount <= 0:
        raise HTTPException(
            status_code=422,
            detail="Itens com valor total zero não entram na comparação de preços.",
        )
    try:
        normalized_quantity, normalized_unit = normalize_fiscal_quantity(
            item.quantity,
            item.unit,
            variant.package_quantity,
            variant.package_unit,
        )
        normalized_unit_price = calculate_normalized_unit_price(
            item.total_amount,
            normalized_quantity,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None

    observation = CatalogPriceObservation(
        user_id=user.id,
        product_id=variant.product_id,
        variant_id=variant.id,
        observed_at=document.issue_at,
        purchase_quantity=Decimal("1"),
        total_price=item.total_amount,
        normalized_quantity=normalized_quantity,
        normalized_unit=normalized_unit,
        normalized_unit_price=normalized_unit_price,
        source_type="fiscal",
        fiscal_document_item_id=item.id,
        source_quantity=item.quantity,
        source_unit=item.unit,
        note=f"NF-e {document.document_number}, item {item.line_number}",
    )
    session.add(observation)
    try:
        await session.commit()
        await session.refresh(observation)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=409,
            detail="Este item fiscal já foi registrado no histórico de preços.",
        ) from None
    return CatalogPriceObservationResponse.model_validate(observation)
