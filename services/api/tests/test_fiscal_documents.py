from fastapi.testclient import TestClient

ACCESS_KEY = "12345678901234567890123456789012345678901234"


def register(test_client: TestClient, email: str) -> dict[str, str]:
    response = test_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "SenhaTeste123"},
    )
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def create_account(test_client: TestClient, headers: dict[str, str], account_type: str = "checking") -> str:
    response = test_client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Conta", "account_type": account_type},
    )
    assert response.status_code == 201
    return response.json()["id"]


def create_category(test_client: TestClient, headers: dict[str, str], category_type: str = "expense") -> str:
    response = test_client.post(
        "/api/v1/finance/categories",
        headers=headers,
        json={"name": "Compras", "category_type": category_type},
    )
    assert response.status_code == 201
    return response.json()["id"]


def nfe_xml(
    *,
    access_key: str = ACCESS_KEY,
    description: str = "Produto de teste",
    amount: str = "45.00",
    model: str = "55",
    authorization_status: str | None = None,
    purpose_code: str = "1",
    referenced_access_key: str | None = None,
    extra_referenced_access_key: str | None = None,
) -> bytes:
    protocol = (
        f"<protNFe><infProt><cStat>{authorization_status}</cStat></infProt></protNFe>"
        if authorization_status is not None
        else ""
    )
    references = ""
    if referenced_access_key is not None:
        references += f"<NFref><refNFe>{referenced_access_key}</refNFe></NFref>"
    if extra_referenced_access_key is not None:
        references += f"<NFref><refNFe>{extra_referenced_access_key}</refNFe></NFref>"
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<nfeProc xmlns="http://www.portalfiscal.inf.br/nfe">
  <NFe>
    <infNFe Id="NFe{access_key}" versao="4.00">
      <ide><mod>{model}</mod><finNFe>{purpose_code}</finNFe>{references}<dhEmi>2026-11-15T12:00:00-03:00</dhEmi><nNF>123</nNF><serie>1</serie></ide>
      <emit><CNPJ>12345678000195</CNPJ><xNome>Loja Exemplo</xNome></emit>
      <dest><CPF>12345678901</CPF><xNome>Comprador</xNome></dest>
      <det nItem="1">
        <prod><cProd>SKU-1</cProd><xProd>{description}</xProd><NCM>12345678</NCM>
          <CFOP>5102</CFOP><uCom>UN</uCom><qCom>1.0000</qCom>
          <vUnCom>{amount}</vUnCom><vProd>{amount}</vProd>
        </prod>
      </det>
      <total><ICMSTot><vNF>{amount}</vNF></ICMSTot></total>
    </infNFe>
  </NFe>
  {protocol}
</nfeProc>""".encode()


def upload(test_client: TestClient, headers: dict[str, str], content: bytes | None = None):
    return test_client.post(
        "/api/v1/fiscal-documents/nfe",
        params={"file_name": "nota.xml"},
        headers={**headers, "X-Timezone": "America/Sao_Paulo"},
        content=content or nfe_xml(),
    )


def create_pantry_product(
    test_client: TestClient, headers: dict[str, str], name: str = "Produto da despensa"
) -> dict:
    response = test_client.post(
        "/api/v1/pantry/products",
        headers=headers,
        json={"name": name, "base_unit": "un", "minimum_quantity": "0.000"},
    )
    assert response.status_code == 201
    return response.json()


def test_nfe_upload_parses_items_and_deduplicates(test_client: TestClient) -> None:
    headers = register(test_client, "fiscal-upload@example.com")
    first = upload(test_client, headers)
    assert first.status_code == 201
    document = first.json()
    assert document["status"] == "pending_review"
    assert document["document_model"] == "55"
    assert document["issuer_name"] == "Loja Exemplo"
    assert document["total_amount"] == "45.00"
    assert document["items"][0]["description"] == "Produto de teste"
    assert document["items"][0]["product_code"] == "SKU-1"

    duplicate = upload(test_client, headers)
    assert duplicate.status_code == 200
    assert duplicate.json()["id"] == document["id"]

    conflict = upload(test_client, headers, nfe_xml(description="Produto alterado"))
    assert conflict.status_code == 409

    authorized = upload(
        test_client,
        headers,
        nfe_xml(
            access_key="32345678901234567890123456789012345678901234",
            authorization_status="100",
        ),
    )
    assert authorized.status_code == 201
    assert authorized.json()["authorization_status"] == "100"


def test_nfe_confirmation_creates_one_expense_and_is_idempotent(test_client: TestClient) -> None:
    headers = register(test_client, "fiscal-confirm@example.com")
    account_id = create_account(test_client, headers)
    category_id = create_category(test_client, headers)
    document = upload(test_client, headers).json()
    payload = {
        "account_id": account_id,
        "category_id": category_id,
        "transaction_type": "expense",
        "description": "Compra da nota fiscal",
    }

    confirmed = test_client.post(
        f"/api/v1/fiscal-documents/{document['id']}/confirm",
        headers=headers,
        json=payload,
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "confirmed"
    assert confirmed.json()["transaction_type"] == "expense"
    transaction_id = confirmed.json()["transaction_id"]

    retry = test_client.post(
        f"/api/v1/fiscal-documents/{document['id']}/confirm",
        headers=headers,
        json=payload,
    )
    assert retry.status_code == 200
    assert retry.json()["transaction_id"] == transaction_id

    transactions = test_client.get("/api/v1/finance/transactions", headers=headers)
    assert transactions.status_code == 200
    posted = [item for item in transactions.json() if item["description"] == "Compra da nota fiscal"]
    assert len(posted) == 1

    changed = test_client.post(
        f"/api/v1/fiscal-documents/{document['id']}/confirm",
        headers=headers,
        json={**payload, "transaction_type": "income"},
    )
    assert changed.status_code == 409


def test_nfe_confirmation_rejects_credit_accounts_and_wrong_categories(test_client: TestClient) -> None:
    headers = register(test_client, "fiscal-validation@example.com")
    credit_account = create_account(test_client, headers, "credit")
    expense_category = create_category(test_client, headers)
    document = upload(test_client, headers).json()
    credit = test_client.post(
        f"/api/v1/fiscal-documents/{document['id']}/confirm",
        headers=headers,
        json={
            "account_id": credit_account,
            "transaction_type": "expense",
            "category_id": expense_category,
        },
    )
    assert credit.status_code == 422

    bank_account = create_account(test_client, headers)
    income_category = create_category(test_client, headers, "income")
    mismatch = test_client.post(
        f"/api/v1/fiscal-documents/{document['id']}/confirm",
        headers=headers,
        json={
            "account_id": bank_account,
            "transaction_type": "expense",
            "category_id": income_category,
        },
    )
    assert mismatch.status_code == 422


def test_nfe_rejection_and_unsupported_protocol_status(test_client: TestClient) -> None:
    headers = register(test_client, "fiscal-reject@example.com")
    document = upload(test_client, headers).json()
    rejected = test_client.post(
        f"/api/v1/fiscal-documents/{document['id']}/reject",
        headers=headers,
        json={"reason": "Documento não pertence a esta pessoa."},
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "rejected"
    assert rejected.json()["review_note"] == "Documento não pertence a esta pessoa."

    retry = test_client.post(
        f"/api/v1/fiscal-documents/{document['id']}/reject",
        headers=headers,
        json={"reason": "Documento não pertence a esta pessoa."},
    )
    assert retry.status_code == 200

    invalid_protocol = upload(
        test_client,
        headers,
        nfe_xml(
            access_key="22345678901234567890123456789012345678901234",
            authorization_status="101",
        ),
    )
    assert invalid_protocol.status_code == 422


def test_nfe_rejects_malformed_and_entity_expansion_xml(test_client: TestClient) -> None:
    headers = register(test_client, "fiscal-xml-security@example.com")
    malformed = upload(test_client, headers, b"<NFe><infNFe>")
    assert malformed.status_code == 422

    hostile = b"""<!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>
<NFe><infNFe>&xxe;</infNFe></NFe>"""
    blocked = upload(test_client, headers, hostile)
    assert blocked.status_code == 422


def test_fiscal_documents_are_private_to_the_owner(test_client: TestClient) -> None:
    owner_headers = register(test_client, "fiscal-owner@example.com")
    other_headers = register(test_client, "fiscal-other@example.com")
    document = upload(test_client, owner_headers).json()
    foreign = test_client.get(
        f"/api/v1/fiscal-documents/{document['id']}",
        headers=other_headers,
    )
    assert foreign.status_code == 404
    assert test_client.get("/api/v1/fiscal-documents", headers=other_headers).json() == []


def test_privacy_export_includes_fiscal_xml_and_extracted_items(test_client: TestClient) -> None:
    headers = register(test_client, "fiscal-export@example.com")
    uploaded = upload(test_client, headers)
    assert uploaded.status_code == 201

    exported = test_client.get("/api/v1/privacy/export", headers=headers)
    assert exported.status_code == 200
    documents = exported.json()["fiscal_documents"]
    items = exported.json()["fiscal_document_items"]
    assert len(documents) == 1
    assert ACCESS_KEY in documents[0]["raw_xml"]
    assert len(items) == 1
    assert items[0]["description"] == "Produto de teste"



def test_confirmed_fiscal_purchase_item_can_be_imported_into_pantry(test_client: TestClient) -> None:
    headers = register(test_client, "fiscal-pantry-import@example.com")
    account_id = create_account(test_client, headers)
    category_id = create_category(test_client, headers)
    document = upload(test_client, headers).json()
    item_id = document["items"][0]["id"]
    assert document["items"][0]["stock_imported"] is False

    confirmed = test_client.post(
        f"/api/v1/fiscal-documents/{document['id']}/confirm",
        headers=headers,
        json={
            "account_id": account_id,
            "category_id": category_id,
            "transaction_type": "expense",
        },
    )
    assert confirmed.status_code == 200

    product = create_pantry_product(test_client, headers)
    payload = {
        "product_id": product["id"],
        "expires_on": "2027-01-15",
        "lot_code": "NF-123-1",
        "occurred_at": "2026-11-15T15:00:00+00:00",
    }
    received = test_client.post(
        f"/api/v1/pantry/fiscal-items/{item_id}/receive",
        headers=headers,
        json=payload,
    )
    assert received.status_code == 200
    assert received.json()["current_quantity"] == "1.000"
    assert received.json()["lots"][0]["unit_cost"] == "45.0000"

    detail = test_client.get(
        f"/api/v1/fiscal-documents/{document['id']}", headers=headers
    )
    assert detail.status_code == 200
    assert detail.json()["items"][0]["stock_imported"] is True

    retry = test_client.post(
        f"/api/v1/pantry/fiscal-items/{item_id}/receive",
        headers=headers,
        json=payload,
    )
    assert retry.status_code == 200
    assert retry.json()["current_quantity"] == "1.000"

    another_product = create_pantry_product(test_client, headers, "Outro produto")
    conflict = test_client.post(
        f"/api/v1/pantry/fiscal-items/{item_id}/receive",
        headers=headers,
        json={**payload, "product_id": another_product["id"]},
    )
    assert conflict.status_code == 409

    operations = test_client.get(
        f"/api/v1/pantry/products/{product['id']}/operations", headers=headers
    )
    assert operations.status_code == 200
    assert len(operations.json()) == 1
    assert operations.json()[0]["fiscal_document_item_id"] == item_id


def test_fiscal_item_stock_import_requires_confirmed_expense_and_known_unit(
    test_client: TestClient,
) -> None:
    headers = register(test_client, "fiscal-pantry-guards@example.com")
    product = create_pantry_product(test_client, headers)
    pending = upload(test_client, headers).json()
    pending_item = pending["items"][0]["id"]
    blocked = test_client.post(
        f"/api/v1/pantry/fiscal-items/{pending_item}/receive",
        headers=headers,
        json={"product_id": product["id"]},
    )
    assert blocked.status_code == 409

    account_id = create_account(test_client, headers)
    category_id = create_category(test_client, headers, "income")
    income_document = upload(
        test_client,
        headers,
        nfe_xml(access_key="22345678901234567890123456789012345678901234"),
    ).json()
    income_confirmed = test_client.post(
        f"/api/v1/fiscal-documents/{income_document['id']}/confirm",
        headers=headers,
        json={
            "account_id": account_id,
            "category_id": category_id,
            "transaction_type": "income",
        },
    )
    assert income_confirmed.status_code == 200
    income_blocked = test_client.post(
        f"/api/v1/pantry/fiscal-items/{income_document['items'][0]['id']}/receive",
        headers=headers,
        json={"product_id": product["id"]},
    )
    assert income_blocked.status_code == 409

    unknown_unit_xml = nfe_xml(
        access_key="32345678901234567890123456789012345678901234"
    ).replace(b"<uCom>UN</uCom>", b"<uCom>CX</uCom>")
    unknown = upload(test_client, headers, unknown_unit_xml).json()
    expense_category_id = create_category(test_client, headers, "expense")
    unknown_confirmed = test_client.post(
        f"/api/v1/fiscal-documents/{unknown['id']}/confirm",
        headers=headers,
        json={
            "account_id": account_id,
            "category_id": expense_category_id,
            "transaction_type": "expense",
        },
    )
    assert unknown_confirmed.status_code == 200
    item_id = unknown["items"][0]["id"]
    unit_required = test_client.post(
        f"/api/v1/pantry/fiscal-items/{item_id}/receive",
        headers=headers,
        json={"product_id": product["id"]},
    )
    assert unit_required.status_code == 422

    overridden = test_client.post(
        f"/api/v1/pantry/fiscal-items/{item_id}/receive",
        headers=headers,
        json={"product_id": product["id"], "unit": "un"},
    )
    assert overridden.status_code == 200, overridden.json()



def test_confirmed_fiscal_revenue_item_can_consume_pantry_stock_idempotently(
    test_client: TestClient,
) -> None:
    headers = register(test_client, "fiscal-stock-out@example.com")
    account_id = create_account(test_client, headers)
    income_category_id = create_category(test_client, headers, "income")
    product = create_pantry_product(test_client, headers, "Produto vendido")

    stocked = test_client.post(
        f"/api/v1/pantry/products/{product['id']}/stock-in",
        headers=headers,
        json={
            "quantity": "3.000",
            "unit": "un",
            "unit_cost": "10.0000",
            "lot_code": "LOTE-VENDA",
            "idempotency_key": "fiscal-stock-out-stock-in",
            "occurred_at": "2026-11-14T12:00:00+00:00",
        },
    )
    assert stocked.status_code == 200
    assert stocked.json()["available_quantity"] == "3.000"

    document = upload(
        test_client,
        headers,
        nfe_xml(
            access_key="42345678901234567890123456789012345678901234",
            description="Produto vendido",
            amount="45.00",
        ),
    ).json()
    item_id = document["items"][0]["id"]
    confirmed = test_client.post(
        f"/api/v1/fiscal-documents/{document['id']}/confirm",
        headers=headers,
        json={
            "account_id": account_id,
            "category_id": income_category_id,
            "transaction_type": "income",
        },
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["items"][0]["stock_consumed"] is False

    payload = {
        "product_id": product["id"],
        "unit": "un",
        "occurred_at": "2026-11-15T15:00:00+00:00",
    }
    consumed = test_client.post(
        f"/api/v1/pantry/fiscal-items/{item_id}/consume",
        headers=headers,
        json=payload,
    )
    assert consumed.status_code == 200
    assert consumed.json()["current_quantity"] == "2.000"
    assert consumed.json()["available_quantity"] == "2.000"

    detail = test_client.get(
        f"/api/v1/fiscal-documents/{document['id']}",
        headers=headers,
    )
    assert detail.status_code == 200
    assert detail.json()["items"][0]["stock_consumed"] is True
    assert detail.json()["items"][0]["stock_imported"] is False

    retry = test_client.post(
        f"/api/v1/pantry/fiscal-items/{item_id}/consume",
        headers=headers,
        json=payload,
    )
    assert retry.status_code == 200
    assert retry.json()["current_quantity"] == "2.000"

    operations = test_client.get(
        f"/api/v1/pantry/products/{product['id']}/operations",
        headers=headers,
    )
    assert operations.status_code == 200
    fiscal_operations = [
        operation
        for operation in operations.json()
        if operation["fiscal_document_item_id"] == item_id
    ]
    assert len(fiscal_operations) == 1
    assert fiscal_operations[0]["operation_type"] == "out"
    assert fiscal_operations[0]["quantity"] == "1.000"

    another_product = create_pantry_product(
        test_client, headers, "Outro produto vendido"
    )
    conflict = test_client.post(
        f"/api/v1/pantry/fiscal-items/{item_id}/consume",
        headers=headers,
        json={**payload, "product_id": another_product["id"]},
    )
    assert conflict.status_code == 409


def test_fiscal_stock_out_requires_confirmed_revenue_and_available_quantity(
    test_client: TestClient,
) -> None:
    headers = register(test_client, "fiscal-stock-out-guards@example.com")
    product = create_pantry_product(test_client, headers)
    account_id = create_account(test_client, headers)
    income_category_id = create_category(test_client, headers, "income")
    expense_category_id = create_category(test_client, headers, "expense")

    pending = upload(
        test_client,
        headers,
        nfe_xml(access_key="52345678901234567890123456789012345678901234"),
    ).json()
    pending_result = test_client.post(
        f"/api/v1/pantry/fiscal-items/{pending['items'][0]['id']}/consume",
        headers=headers,
        json={"product_id": product["id"], "unit": "un"},
    )
    assert pending_result.status_code == 409

    expense = upload(
        test_client,
        headers,
        nfe_xml(access_key="62345678901234567890123456789012345678901234"),
    ).json()
    expense_confirmed = test_client.post(
        f"/api/v1/fiscal-documents/{expense['id']}/confirm",
        headers=headers,
        json={
            "account_id": account_id,
            "category_id": expense_category_id,
            "transaction_type": "expense",
        },
    )
    assert expense_confirmed.status_code == 200
    expense_result = test_client.post(
        f"/api/v1/pantry/fiscal-items/{expense['items'][0]['id']}/consume",
        headers=headers,
        json={"product_id": product["id"], "unit": "un"},
    )
    assert expense_result.status_code == 409

    income = upload(
        test_client,
        headers,
        nfe_xml(access_key="72345678901234567890123456789012345678901234"),
    ).json()
    income_confirmed = test_client.post(
        f"/api/v1/fiscal-documents/{income['id']}/confirm",
        headers=headers,
        json={
            "account_id": account_id,
            "category_id": income_category_id,
            "transaction_type": "income",
        },
    )
    assert income_confirmed.status_code == 200
    insufficient = test_client.post(
        f"/api/v1/pantry/fiscal-items/{income['items'][0]['id']}/consume",
        headers=headers,
        json={"product_id": product["id"], "unit": "un"},
    )
    assert insufficient.status_code == 409



def test_return_nfe_is_identified_and_cannot_create_ordinary_financial_transaction(
    test_client: TestClient,
) -> None:
    headers = register(test_client, "fiscal-return-purpose@example.com")
    account_id = create_account(test_client, headers)
    category_id = create_category(test_client, headers, "income")
    original_key = "82345678901234567890123456789012345678901234"
    returned = upload(
        test_client,
        headers,
        nfe_xml(
            access_key="92345678901234567890123456789012345678901234",
            purpose_code="4",
            referenced_access_key=original_key,
        ),
    )
    assert returned.status_code == 201
    document = returned.json()
    assert document["purpose_code"] == "4"
    assert document["referenced_access_key"] == original_key
    assert document["status"] == "pending_review"

    blocked = test_client.post(
        f"/api/v1/fiscal-documents/{document['id']}/confirm",
        headers=headers,
        json={
            "account_id": account_id,
            "category_id": category_id,
            "transaction_type": "income",
        },
    )
    assert blocked.status_code == 409
    detail = test_client.get(
        f"/api/v1/fiscal-documents/{document['id']}", headers=headers
    )
    assert detail.status_code == 200
    assert detail.json()["transaction_id"] is None

    missing_reference = upload(
        test_client,
        headers,
        nfe_xml(
            access_key="10345678901234567890123456789012345678901234",
            purpose_code="4",
        ),
    )
    assert missing_reference.status_code == 422

    ambiguous_reference = upload(
        test_client,
        headers,
        nfe_xml(
            access_key="11345678901234567890123456789012345678901234",
            purpose_code="4",
            referenced_access_key=original_key,
            extra_referenced_access_key="12345678901234567890123456789012345678901234",
        ),
    )
    assert ambiguous_reference.status_code == 422
