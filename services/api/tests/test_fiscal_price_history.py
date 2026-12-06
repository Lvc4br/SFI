import uuid
from decimal import Decimal

from fastapi.testclient import TestClient


def register(test_client: TestClient, email: str) -> dict[str, str]:
    response = test_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "SenhaTeste123"},
    )
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def create_account(test_client: TestClient, headers: dict[str, str]) -> str:
    response = test_client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Conta", "account_type": "checking"},
    )
    assert response.status_code == 201
    return response.json()["id"]


def create_category(test_client: TestClient, headers: dict[str, str], kind: str) -> str:
    response = test_client.post(
        "/api/v1/finance/categories",
        headers=headers,
        json={"name": f"Categoria {kind} {uuid.uuid4().hex[:8]}", "category_type": kind},
    )
    assert response.status_code == 201
    return response.json()["id"]


def upload(
    test_client: TestClient,
    headers: dict[str, str],
    *,
    access_key: str,
    unit: str = "UN",
    quantity: str = "1.0000",
    line_total: str = "45.00",
) -> dict:
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<nfeProc xmlns="http://www.portalfiscal.inf.br/nfe">
  <NFe>
    <infNFe Id="NFe{access_key}" versao="4.00">
      <ide><mod>55</mod><dhEmi>2026-11-15T12:00:00-03:00</dhEmi><nNF>123</nNF><serie>1</serie></ide>
      <emit><CNPJ>12345678000195</CNPJ><xNome>Loja Exemplo</xNome></emit>
      <dest><CPF>12345678901</CPF><xNome>Comprador</xNome></dest>
      <det nItem="1">
        <prod><cProd>SKU-1</cProd><xProd>Arroz</xProd><NCM>12345678</NCM>
          <CFOP>5102</CFOP><uCom>{unit}</uCom><qCom>{quantity}</qCom>
          <vUnCom>{line_total}</vUnCom><vProd>{line_total}</vProd>
        </prod>
      </det>
      <total><ICMSTot><vNF>{line_total}</vNF></ICMSTot></total>
    </infNFe>
  </NFe>
</nfeProc>""".encode()
    response = test_client.post(
        "/api/v1/fiscal-documents/nfe",
        params={"file_name": "nota.xml"},
        headers={**headers, "X-Timezone": "America/Sao_Paulo"},
        content=xml,
    )
    assert response.status_code == 201
    return response.json()


def confirm(
    test_client: TestClient,
    headers: dict[str, str],
    document: dict,
    kind: str = "expense",
) -> dict:
    account_id = create_account(test_client, headers)
    category_id = create_category(test_client, headers, kind)
    response = test_client.post(
        f"/api/v1/fiscal-documents/{document['id']}/confirm",
        headers=headers,
        json={
            "account_id": account_id,
            "category_id": category_id,
            "transaction_type": kind,
        },
    )
    assert response.status_code == 200
    return response.json()


def create_variant(
    test_client: TestClient,
    headers: dict[str, str],
    package_quantity: str,
    package_unit: str,
    name: str = "Apresentação",
) -> tuple[str, str]:
    product = test_client.post(
        "/api/v1/catalog/products",
        headers=headers,
        json={"name": "Arroz"},
    )
    assert product.status_code == 201
    variant = test_client.post(
        f"/api/v1/catalog/products/{product.json()['id']}/variants",
        headers=headers,
        json={
            "variant_name": name,
            "package_quantity": package_quantity,
            "package_unit": package_unit,
        },
    )
    assert variant.status_code == 201
    return product.json()["id"], variant.json()["id"]


def map_price(
    test_client: TestClient,
    headers: dict[str, str],
    document: dict,
    product_id: str,
    variant_id: str,
):
    item_id = document["items"][0]["id"]
    return test_client.post(
        f"/api/v1/fiscal-documents/{document['id']}/items/{item_id}/catalog-price",
        headers=headers,
        json={"product_id": product_id, "variant_id": variant_id},
    )


def test_confirmed_expense_item_creates_idempotent_fiscal_price_observation(
    test_client: TestClient,
) -> None:
    headers = register(test_client, "fiscal-price-map@example.com")
    document = upload(
        test_client,
        headers,
        access_key="42345678901234567890123456789012345678901234",
        unit="UN",
        quantity="2.0000",
        line_total="50.00",
    )
    confirmed = confirm(test_client, headers, document)
    product_id, variant_id = create_variant(
        test_client, headers, "5", "kg", "Pacote 5 kg"
    )

    mapped = map_price(test_client, headers, confirmed, product_id, variant_id)
    assert mapped.status_code == 201
    observation = mapped.json()
    assert observation["source_type"] == "fiscal"
    assert observation["fiscal_document_item_id"] == document["items"][0]["id"]
    assert observation["source_unit"] == "UN"
    assert observation["source_quantity"] == "2.0000"
    assert observation["purchase_quantity"] == "1.000"
    assert observation["normalized_quantity"] == "10000.000000"
    assert observation["normalized_unit"] == "g"
    assert Decimal(observation["normalized_unit_price"]) == Decimal("0.005")

    retry = map_price(test_client, headers, confirmed, product_id, variant_id)
    assert retry.status_code == 200
    assert retry.json()["id"] == observation["id"]

    other_variant = test_client.post(
        f"/api/v1/catalog/products/{product_id}/variants",
        headers=headers,
        json={
            "variant_name": "Pacote 1 kg",
            "package_quantity": "1",
            "package_unit": "kg",
        },
    )
    assert other_variant.status_code == 201
    conflict = map_price(
        test_client, headers, confirmed, product_id, other_variant.json()["id"]
    )
    assert conflict.status_code == 409

    detail = test_client.get(
        f"/api/v1/fiscal-documents/{document['id']}",
        headers=headers,
    )
    assert detail.status_code == 200
    assert detail.json()["items"][0]["price_recorded"] is True


def test_fiscal_weight_units_normalize_and_incompatible_units_are_rejected(
    test_client: TestClient,
) -> None:
    headers = register(test_client, "fiscal-price-weight@example.com")
    document = upload(
        test_client,
        headers,
        access_key="52345678901234567890123456789012345678901234",
        unit="G",
        quantity="500.0000",
        line_total="6.00",
    )
    confirmed = confirm(test_client, headers, document)
    product_id, variant_id = create_variant(
        test_client, headers, "1", "kg", "Pacote 1 kg"
    )
    mapped = map_price(test_client, headers, confirmed, product_id, variant_id)
    assert mapped.status_code == 201
    assert mapped.json()["normalized_quantity"] == "500.000000"
    assert mapped.json()["normalized_unit"] == "g"
    assert Decimal(mapped.json()["normalized_unit_price"]) == Decimal("0.012")

    volume_document = upload(
        test_client,
        headers,
        access_key="62345678901234567890123456789012345678901234",
        unit="L",
        quantity="1.0000",
        line_total="4.00",
    )
    volume_confirmed = confirm(test_client, headers, volume_document)
    incompatible = map_price(
        test_client, headers, volume_confirmed, product_id, variant_id
    )
    assert incompatible.status_code == 422


def test_fiscal_price_mapping_requires_confirmed_expense_and_supported_unit(
    test_client: TestClient,
) -> None:
    headers = register(test_client, "fiscal-price-guards@example.com")
    pending = upload(
        test_client,
        headers,
        access_key="72345678901234567890123456789012345678901234",
    )
    product_id, variant_id = create_variant(
        test_client, headers, "1", "un", "Unidade"
    )
    blocked_pending = map_price(
        test_client, headers, pending, product_id, variant_id
    )
    assert blocked_pending.status_code == 409

    income_document = upload(
        test_client,
        headers,
        access_key="82345678901234567890123456789012345678901234",
    )
    income_confirmed = confirm(test_client, headers, income_document, "income")
    blocked_income = map_price(
        test_client, headers, income_confirmed, product_id, variant_id
    )
    assert blocked_income.status_code == 409

    unknown_document = upload(
        test_client,
        headers,
        access_key="92345678901234567890123456789012345678901234",
        unit="BAG",
    )
    unknown_confirmed = confirm(test_client, headers, unknown_document)
    unsupported = map_price(
        test_client, headers, unknown_confirmed, product_id, variant_id
    )
    assert unsupported.status_code == 422


def test_fiscal_price_mapping_is_private_to_document_owner(
    test_client: TestClient,
) -> None:
    owner = register(test_client, "fiscal-price-owner@example.com")
    other = register(test_client, "fiscal-price-other@example.com")
    document = upload(
        test_client,
        owner,
        access_key="10345678901234567890123456789012345678901234",
    )
    confirmed = confirm(test_client, owner, document)
    product_id, variant_id = create_variant(
        test_client, owner, "1", "un", "Unidade"
    )
    foreign = map_price(
        test_client, other, confirmed, product_id, variant_id
    )
    assert foreign.status_code == 404
