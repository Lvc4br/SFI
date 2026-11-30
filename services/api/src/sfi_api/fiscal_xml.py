from __future__ import annotations

import hashlib
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any


class FiscalXmlError(ValueError):
    pass


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _child(element: ET.Element, name: str) -> ET.Element | None:
    return next((item for item in element if _local_name(item.tag) == name), None)


def _text(element: ET.Element | None, name: str, *, required: bool = False) -> str | None:
    child = _child(element, name) if element is not None else None
    value = child.text.strip() if child is not None and child.text else None
    if required and not value:
        raise FiscalXmlError(f"Campo obrigatório ausente no XML: {name}")
    return value


def _decimal(value: str | None, field: str) -> Decimal:
    if value is None:
        raise FiscalXmlError(f"Campo numérico ausente: {field}")
    try:
        result = Decimal(value)
    except InvalidOperation as exc:
        raise FiscalXmlError(f"Campo numérico inválido: {field}") from exc
    if not result.is_finite():
        raise FiscalXmlError(f"Campo numérico inválido: {field}")
    return result


def _datetime(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        try:
            parsed = datetime.combine(datetime.fromisoformat(value).date(), datetime.min.time())
        except ValueError as exc:
            raise FiscalXmlError("Data de emissão inválida.") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _valid_access_key(value: str) -> bool:
    if len(value) != 44 or not value.isdigit():
        return False
    weights = (2, 3, 4, 5, 6, 7, 8, 9)
    total = sum(int(digit) * weights[index % len(weights)] for index, digit in enumerate(reversed(value[:43])))
    remainder = total % 11
    check_digit = 0 if remainder in (0, 1) else 11 - remainder
    return check_digit == int(value[-1])


def parse_nfe_xml(content: bytes) -> dict[str, Any]:
    if not content or len(content) > 2 * 1024 * 1024:
        raise FiscalXmlError("O XML deve ter conteúdo e no máximo 2 MiB.")
    try:
        decoded = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise FiscalXmlError("O XML precisa usar UTF-8.") from exc
    upper = decoded.upper()
    if "<!DOCTYPE" in upper or "<!ENTITY" in upper:
        raise FiscalXmlError("Declarações DTD e entidades não são aceitas.")
    try:
        root = ET.fromstring(decoded)
    except ET.ParseError as exc:
        raise FiscalXmlError("XML inválido.") from exc
    info = next((item for item in root.iter() if _local_name(item.tag) == "infNFe"), None)
    if info is None:
        raise FiscalXmlError("O arquivo não contém uma NF-e (infNFe).")
    identifier = info.attrib.get("Id", "")
    access_key = identifier.removeprefix("NFe")
    if not _valid_access_key(access_key):
        raise FiscalXmlError("Chave de acesso da NF-e inválida.")
    ide = _child(info, "ide")
    emit = _child(info, "emit")
    total = _child(info, "total")
    icms_total = _child(total, "ICMSTot") if total is not None else None
    issuer_tax_id = _text(emit, "CNPJ") or _text(emit, "CPF")
    issuer_name = _text(emit, "xNome", required=True)
    number = _text(ide, "nNF", required=True)
    series = _text(ide, "serie", required=True)
    issued = _text(ide, "dhEmi") or _text(ide, "dEmi")
    if issued is None:
        raise FiscalXmlError("Data de emissão ausente.")
    total_amount = _decimal(_text(icms_total, "vNF"), "vNF")
    if total_amount <= 0:
        raise FiscalXmlError("O valor total da NF-e deve ser maior que zero.")
    items = []
    for detail in (item for item in info if _local_name(item.tag) == "det"):
        try:
            item_number = int(detail.attrib.get("nItem", len(items) + 1))
        except ValueError as exc:
            raise FiscalXmlError("Número do item inválido na NF-e.") from exc
        if item_number < 1 or item_number > 32767:
            raise FiscalXmlError("Número do item fora do intervalo permitido.")
        product = _child(detail, "prod")
        if product is None:
            raise FiscalXmlError("Item da NF-e sem bloco de produto.")
        quantity = _decimal(_text(product, "qCom"), "qCom")
        unit_price = _decimal(_text(product, "vUnCom"), "vUnCom")
        total_price = _decimal(_text(product, "vProd"), "vProd")
        if quantity <= 0 or unit_price < 0 or total_price < 0:
            raise FiscalXmlError("Quantidade ou preço inválido em item da NF-e.")
        barcode = _text(product, "cEAN")
        if not barcode or barcode.strip().upper() in {"SEM GTIN", "SEMGTIN"} or set(barcode) == {"0"}:
            barcode = None
        items.append({
            "item_number": item_number,
            "supplier_code": _text(product, "cProd"),
            "barcode": barcode,
            "description": _text(product, "xProd", required=True),
            "ncm": _text(product, "NCM"),
            "cfop": _text(product, "CFOP"),
            "unit": _text(product, "uCom", required=True),
            "quantity": quantity,
            "unit_price": unit_price,
            "total_price": total_price,
        })
    if not items:
        raise FiscalXmlError("A NF-e não possui itens de produto.")
    return {
        "access_key": access_key,
        "document_number": number,
        "series": series,
        "issuer_name": issuer_name,
        "issuer_tax_id": issuer_tax_id,
        "issued_at": _datetime(issued),
        "total_amount": total_amount,
        "currency": "BRL",
        "xml_sha256": hashlib.sha256(content).hexdigest(),
        "items": items,
    }
