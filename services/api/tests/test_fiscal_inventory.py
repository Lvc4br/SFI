# ruff: noqa: E501
from fastapi.testclient import TestClient

from sfi_api.fiscal_xml import FiscalXmlError, parse_nfe_xml


def access_key() -> str:
    base = "1" * 43
    weights = (2, 3, 4, 5, 6, 7, 8, 9)
    total = sum(int(digit) * weights[index % len(weights)] for index, digit in enumerate(reversed(base)))
    remainder = total % 11
    check_digit = 0 if remainder in (0, 1) else 11 - remainder
    return base + str(check_digit)


def nfe_xml(name: str = "Arroz") -> bytes:
    key = access_key()
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<NFe xmlns="http://www.portalfiscal.inf.br/nfe">
  <infNFe Id="NFe{key}">
    <ide><nNF>123</nNF><serie>1</serie><dhEmi>2026-11-20T12:00:00-03:00</dhEmi></ide>
    <emit><CNPJ>12345678000195</CNPJ><xNome>Fornecedor Teste</xNome></emit>
    <det nItem="1"><prod><cProd>AR001</cProd><cEAN>7891234567890</cEAN><xProd>{name}</xProd><NCM>10063021</NCM><CFOP>5102</CFOP><uCom>UN</uCom><qCom>2.0000</qCom><vUnCom>10.0000</vUnCom><vProd>20.00</vProd></prod></det>
    <total><ICMSTot><vNF>20.00</vNF></ICMSTot></total>
  </infNFe>
</NFe>""".encode()


def register(client: TestClient, email: str) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "SenhaTeste123"},
    )
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def create_account(client: TestClient, headers: dict[str, str]) -> str:
    response = client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Conta corrente", "account_type": "checking"},
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_nfe_parser_reads_header_and_items() -> None:
    parsed = parse_nfe_xml(nfe_xml())
    assert parsed["document_number"] == "123"
    assert parsed["issuer_name"] == "Fornecedor Teste"
    assert parsed["total_amount"] == 20
    assert len(parsed["items"]) == 1
    assert parsed["items"][0]["quantity"] == 2


def test_nfe_parser_rejects_dtd_and_invalid_access_key() -> None:
    try:
        parse_nfe_xml(b'<!DOCTYPE foo [<!ENTITY x "boom">]><foo>&x;</foo>')
    except FiscalXmlError as exc:
        assert "DTD" in str(exc)
    else:
        raise AssertionError("DTD deve ser recusado")

    invalid = nfe_xml().replace(access_key().encode(), b"0" * 43 + b"1")
    try:
        parse_nfe_xml(invalid)
    except FiscalXmlError as exc:
        assert "Chave de acesso" in str(exc)
    else:
        raise AssertionError("Chave inválida deve ser recusada")


def test_import_nfe_creates_expense_and_inventory_once(client: TestClient) -> None:
    headers = register(client, "fiscal-import@example.com")
    account_id = create_account(client, headers)
    url = f"/api/v1/fiscal/documents/import-xml?account_id={account_id}"
    payload = nfe_xml()
    imported = client.post(url, headers=headers, content=payload)
    assert imported.status_code == 201
    assert imported.json()["total_amount"] == "20.00"
    assert len(imported.json()["items"]) == 1

    retry = client.post(url, headers=headers, content=payload)
    assert retry.status_code == 200
    assert retry.json()["id"] == imported.json()["id"]

    products = client.get("/api/v1/inventory/products", headers=headers)
    assert products.status_code == 200
    assert len(products.json()) == 1
    assert products.json()[0]["on_hand_quantity"] == "2.0000"
    product_id = products.json()[0]["id"]
    consumption = {
        "quantity": "1.0000",
        "occurred_at": "2026-11-21T12:00:00-03:00",
        "idempotency_key": "inventory-consumption-001",
    }
    consumed = client.post(
        f"/api/v1/inventory/products/{product_id}/consumption",
        headers=headers,
        json=consumption,
    )
    assert consumed.status_code == 201
    retry_consumption = client.post(
        f"/api/v1/inventory/products/{product_id}/consumption",
        headers=headers,
        json=consumption,
    )
    assert retry_consumption.status_code == 200
    remaining = client.get("/api/v1/inventory/products", headers=headers).json()[0]
    assert remaining["on_hand_quantity"] == "1.0000"

    insufficient = client.post(
        f"/api/v1/inventory/products/{product_id}/consumption",
        headers=headers,
        json={
            "quantity": "2.0000",
            "occurred_at": "2026-11-22T12:00:00-03:00",
            "idempotency_key": "inventory-consumption-002",
        },
    )
    assert insufficient.status_code == 422

    transactions = client.get(
        "/api/v1/finance/transactions/page?limit=100&offset=0",
        headers=headers,
    ).json()["items"]
    assert len(transactions) == 1
    assert transactions[0]["amount"] == "20.00"

    changed = client.post(url, headers=headers, content=nfe_xml("Arroz alterado"))
    assert changed.status_code == 409


def test_fiscal_documents_are_private_to_each_user(client: TestClient) -> None:
    owner = register(client, "fiscal-owner@example.com")
    other = register(client, "fiscal-other@example.com")
    account_id = create_account(client, owner)
    response = client.post(
        f"/api/v1/fiscal/documents/import-xml?account_id={account_id}",
        headers=owner,
        content=nfe_xml(),
    )
    assert response.status_code == 201
    assert client.get("/api/v1/fiscal/documents", headers=other).json() == []
    assert client.get("/api/v1/inventory/products", headers=other).json() == []
