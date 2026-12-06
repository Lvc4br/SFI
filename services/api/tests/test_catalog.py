from fastapi.testclient import TestClient


def register(test_client: TestClient, email: str) -> str:
    response = test_client.post("/api/v1/auth/register", json={"email": email, "password": "SenhaTeste123"})
    assert response.status_code == 201
    return response.json()["access_token"]


def test_catalog_product_and_variant_lifecycle(test_client: TestClient):
    headers = {"Authorization": f"Bearer {register(test_client, 'catalog-owner@example.com')}"}
    created = test_client.post("/api/v1/catalog/products", headers=headers, json={
        "name": "Arroz", "brand": "Marca A", "category": "Mercearia", "barcode": "7891234567895"
    })
    assert created.status_code == 201
    product = created.json()
    assert product["variants"] == []

    variant = test_client.post(f"/api/v1/catalog/products/{product['id']}/variants", headers=headers, json={
        "variant_name": "Pacote 5 kg", "barcode": "7891234567896",
        "package_quantity": "5", "package_unit": "kg"
    })
    assert variant.status_code == 201
    listed = test_client.get("/api/v1/catalog/products?q=arroz", headers=headers)
    assert listed.status_code == 200
    assert listed.json()[0]["variants"][0]["variant_name"] == "Pacote 5 kg"


def test_catalog_isolation_and_duplicate_barcode(test_client: TestClient):
    owner = {"Authorization": f"Bearer {register(test_client, 'catalog-isolation-owner@example.com')}"}
    other = {"Authorization": f"Bearer {register(test_client, 'catalog-isolation-other@example.com')}"}
    created = test_client.post("/api/v1/catalog/products", headers=owner, json={"name": "Feijão", "barcode": "7891234567801"})
    product_id = created.json()["id"]
    assert test_client.get(f"/api/v1/catalog/products/{product_id}", headers=other).status_code == 404
    duplicate = test_client.post("/api/v1/catalog/products", headers=owner, json={"name": "Feijão duplicado", "barcode": "7891234567801"})
    assert duplicate.status_code == 409


def test_catalog_rejects_invalid_variant_unit(test_client: TestClient):
    headers = {"Authorization": f"Bearer {register(test_client, 'catalog-unit-owner@example.com')}"}
    product = test_client.post("/api/v1/catalog/products", headers=headers, json={"name": "Leite"}).json()
    invalid = test_client.post(f"/api/v1/catalog/products/{product['id']}/variants", headers=headers, json={
        "variant_name": "Caixa", "package_quantity": "1", "package_unit": "invalid"
    })
    assert invalid.status_code == 422
