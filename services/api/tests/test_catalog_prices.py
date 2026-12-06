from decimal import Decimal

from fastapi.testclient import TestClient


def register(test_client: TestClient, email: str) -> dict[str, str]:
    response = test_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "SenhaTeste123"},
    )
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def create_product(test_client: TestClient, headers: dict[str, str]) -> dict:
    response = test_client.post(
        "/api/v1/catalog/products",
        headers=headers,
        json={"name": "Arroz"},
    )
    assert response.status_code == 201
    return response.json()


def create_variant(
    test_client: TestClient,
    headers: dict[str, str],
    product_id: str,
    name: str,
    quantity: str,
    unit: str,
) -> dict:
    response = test_client.post(
        f"/api/v1/catalog/products/{product_id}/variants",
        headers=headers,
        json={
            "variant_name": name,
            "package_quantity": quantity,
            "package_unit": unit,
        },
    )
    assert response.status_code == 201
    return response.json()


def add_price(
    test_client: TestClient,
    headers: dict[str, str],
    product_id: str,
    variant_id: str,
    quantity: str,
    total: str,
) -> dict:
    response = test_client.post(
        f"/api/v1/catalog/products/{product_id}/variants/{variant_id}/prices",
        headers=headers,
        json={"purchase_quantity": quantity, "total_price": total},
    )
    assert response.status_code == 201
    return response.json()


def test_price_history_normalizes_mass_and_compares_only_compatible_units(
    test_client: TestClient,
) -> None:
    headers = register(test_client, "catalog-prices@example.com")
    product = create_product(test_client, headers)
    five_kg = create_variant(
        test_client, headers, product["id"], "Pacote 5 kg", "5", "kg"
    )
    one_kg = create_variant(
        test_client, headers, product["id"], "Pacote 1 kg", "1", "kg"
    )
    five_kg_price = add_price(
        test_client, headers, product["id"], five_kg["id"], "2", "20.00"
    )
    one_kg_price = add_price(
        test_client, headers, product["id"], one_kg["id"], "2", "12.00"
    )

    assert five_kg_price["normalized_quantity"] == "10000.000000"
    assert five_kg_price["normalized_unit"] == "g"
    assert five_kg_price["source_type"] == "manual"
    assert five_kg_price["fiscal_document_item_id"] is None
    assert Decimal(five_kg_price["normalized_unit_price"]) == Decimal("0.002")
    assert one_kg_price["normalized_quantity"] == "2000.000000"
    assert Decimal(one_kg_price["normalized_unit_price"]) == Decimal("0.006")

    history = test_client.get(
        f"/api/v1/catalog/products/{product['id']}/variants/{five_kg['id']}/prices",
        headers=headers,
    )
    assert history.status_code == 200
    assert len(history.json()) == 1

    comparison = test_client.get(
        f"/api/v1/catalog/products/{product['id']}/price-comparison?window_days=90",
        headers=headers,
    )
    assert comparison.status_code == 200
    assert len(comparison.json()["groups"]) == 1
    variants = comparison.json()["groups"][0]["variants"]
    best = next(item for item in variants if item["best_value"])
    other = next(item for item in variants if item["variant_id"] != best["variant_id"])
    assert best["variant_id"] == five_kg["id"]
    assert other["best_value"] is False


def test_price_history_uses_canonical_volume_and_count_units(
    test_client: TestClient,
) -> None:
    headers = register(test_client, "catalog-price-units@example.com")
    product = create_product(test_client, headers)
    liters = create_variant(
        test_client, headers, product["id"], "Garrafa 1,5 L", "1.5", "l"
    )
    pieces = create_variant(
        test_client, headers, product["id"], "Pacote 6 unidades", "6", "un"
    )
    volume = add_price(
        test_client, headers, product["id"], liters["id"], "2", "9.00"
    )
    count = add_price(
        test_client, headers, product["id"], pieces["id"], "2", "12.00"
    )
    assert volume["normalized_quantity"] == "3000.000000"
    assert volume["normalized_unit"] == "ml"
    assert count["normalized_quantity"] == "12.000000"
    assert count["normalized_unit"] == "un"

    comparison = test_client.get(
        f"/api/v1/catalog/products/{product['id']}/price-comparison",
        headers=headers,
    )
    assert comparison.status_code == 200
    assert {group["normalized_unit"] for group in comparison.json()["groups"]} == {
        "ml",
        "un",
    }


def test_price_history_is_private_and_rejects_invalid_observations(
    test_client: TestClient,
) -> None:
    owner = register(test_client, "catalog-price-owner@example.com")
    other = register(test_client, "catalog-price-other@example.com")
    product = create_product(test_client, owner)
    variant = create_variant(
        test_client, owner, product["id"], "Caixa 1 L", "1", "l"
    )
    foreign = test_client.get(
        f"/api/v1/catalog/products/{product['id']}/variants/{variant['id']}/prices",
        headers=other,
    )
    assert foreign.status_code == 404

    zero = test_client.post(
        f"/api/v1/catalog/products/{product['id']}/variants/{variant['id']}/prices",
        headers=owner,
        json={"purchase_quantity": "1", "total_price": "0"},
    )
    assert zero.status_code == 422
    naive_date = test_client.post(
        f"/api/v1/catalog/products/{product['id']}/variants/{variant['id']}/prices",
        headers=owner,
        json={
            "purchase_quantity": "1",
            "total_price": "4.50",
            "observed_at": "2026-12-06T10:00:00",
        },
    )
    assert naive_date.status_code == 422
    invalid_window = test_client.get(
        f"/api/v1/catalog/products/{product['id']}/price-comparison?window_days=0",
        headers=owner,
    )
    assert invalid_window.status_code == 422



def test_package_price_suggestion_uses_median_normalized_history(
    test_client: TestClient,
) -> None:
    headers = register(test_client, "catalog-price-suggestion@example.com")
    product = create_product(test_client, headers)
    variant = create_variant(
        test_client, headers, product["id"], "Pacote 5 kg", "5", "kg"
    )
    add_price(test_client, headers, product["id"], variant["id"], "2", "20.00")
    add_price(test_client, headers, product["id"], variant["id"], "2", "30.00")

    suggestion = test_client.get(
        f"/api/v1/catalog/products/{product['id']}/variants/{variant['id']}/price-suggestion",
        headers=headers,
    )
    assert suggestion.status_code == 200
    assert suggestion.json()["observation_count"] == 2
    assert suggestion.json()["median_package_price"] == "12.50"
    assert suggestion.json()["latest_package_price"] in {"10.00", "15.00"}
    assert suggestion.json()["latest_observed_at"] is not None
