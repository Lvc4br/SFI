# ruff: noqa: E501
from fastapi.testclient import TestClient


def register(test_client: TestClient, email: str) -> dict[str, str]:
    response = test_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "SenhaTeste123"},
    )
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def position_payload(**overrides):
    payload = {
        "name": "Fundo de índice",
        "symbol": "BOVA11",
        "asset_type": "etf",
        "market": "B3",
        "currency": "BRL",
        "quantity": "10.00000000",
        "tracking_start_date": "2026-12-04",
        "average_cost_unit": "20.00000000",
        "current_price_unit": "25.00000000",
        "price_date": "2026-12-04",
        "price_source": "Preço informado manualmente",
        "notes": "Posição de teste",
        "idempotency_key": "portfolio-position-create-001",
    }
    return {**payload, **overrides}


def test_create_position_links_patrimony_and_calculates_nominal_result(test_client: TestClient) -> None:
    headers = register(test_client, "investment-position@example.com")
    response = test_client.post(
        "/api/v1/wealth/investments",
        headers=headers,
        json=position_payload(),
    )
    assert response.status_code == 201
    data = response.json()
    assert data["cost_basis"] == "200.00"
    assert data["market_value"] == "250.00"
    assert data["unrealized_gain"] == "50.00"
    assert data["unrealized_return_percent"] == "25.00"

    positions = test_client.get("/api/v1/wealth/investments", headers=headers)
    assert positions.status_code == 200
    assert len(positions.json()) == 1
    assert positions.json()[0]["patrimony_item_id"] == data["patrimony_item_id"]

    net_worth = test_client.get("/api/v1/wealth/net-worth", headers=headers)
    assert net_worth.status_code == 200
    assert net_worth.json()["totals_by_currency"][0]["assets"] == "250.00"


def test_create_position_is_idempotent_and_rejects_changed_payload(test_client: TestClient) -> None:
    headers = register(test_client, "investment-idempotency@example.com")
    payload = position_payload()
    first = test_client.post("/api/v1/wealth/investments", headers=headers, json=payload)
    retry = test_client.post("/api/v1/wealth/investments", headers=headers, json=payload)
    assert first.status_code == 201
    assert retry.status_code == 200
    assert retry.json()["id"] == first.json()["id"]

    changed = test_client.post(
        "/api/v1/wealth/investments",
        headers=headers,
        json={**payload, "quantity": "11.00000000"},
    )
    assert changed.status_code == 409


def test_price_updates_keep_history_and_do_not_replace_newer_valuation(test_client: TestClient) -> None:
    headers = register(test_client, "investment-valuation@example.com")
    created = test_client.post(
        "/api/v1/wealth/investments",
        headers=headers,
        json=position_payload(),
    )
    position_id = created.json()["id"]

    update_payload = {
        "unit_price": "30.00000000",
        "price_date": "2026-12-05",
        "source": "Preço informado pelo usuário",
        "idempotency_key": "portfolio-valuation-update-001",
    }
    updated = test_client.post(
        f"/api/v1/wealth/investments/{position_id}/valuations",
        headers=headers,
        json=update_payload,
    )
    assert updated.status_code == 201

    retry = test_client.post(
        f"/api/v1/wealth/investments/{position_id}/valuations",
        headers=headers,
        json=update_payload,
    )
    assert retry.status_code == 200
    assert retry.json()["id"] == updated.json()["id"]

    historical = test_client.post(
        f"/api/v1/wealth/investments/{position_id}/valuations",
        headers=headers,
        json={
            "unit_price": "22.00000000",
            "price_date": "2026-12-01",
            "source": "Registro histórico manual",
            "idempotency_key": "portfolio-valuation-update-002",
        },
    )
    assert historical.status_code == 201

    positions = test_client.get("/api/v1/wealth/investments", headers=headers)
    assert positions.json()[0]["current_price_unit"] == "30.00000000"
    assert positions.json()[0]["market_value"] == "300.00"

    history = test_client.get(
        f"/api/v1/wealth/investments/{position_id}/valuations?limit=10",
        headers=headers,
    )
    assert history.status_code == 200
    assert [row["price_date"] for row in history.json()] == [
        "2026-12-05",
        "2026-12-04",
        "2026-12-01",
    ]
    net_worth = test_client.get("/api/v1/wealth/net-worth", headers=headers)
    assert net_worth.json()["totals_by_currency"][0]["assets"] == "300.00"


def test_position_can_link_existing_investment_patrimony_item_without_duplicate(test_client: TestClient) -> None:
    headers = register(test_client, "investment-legacy-link@example.com")
    item = test_client.post(
        "/api/v1/wealth/patrimony",
        headers=headers,
        json={
            "item_type": "asset",
            "name": "ETF legado",
            "category": "investment",
            "current_value": "250.00",
            "currency": "BRL",
            "valuation_date": "2026-12-04",
        },
    )
    assert item.status_code == 201

    created = test_client.post(
        "/api/v1/wealth/investments",
        headers=headers,
        json=position_payload(patrimony_item_id=item.json()["id"]),
    )
    assert created.status_code == 201
    net_worth = test_client.get("/api/v1/wealth/net-worth", headers=headers)
    assert net_worth.json()["totals_by_currency"][0]["assets"] == "250.00"

    duplicate_link = test_client.post(
        "/api/v1/wealth/investments",
        headers=headers,
        json=position_payload(idempotency_key="portfolio-position-create-002", patrimony_item_id=item.json()["id"]),
    )
    assert duplicate_link.status_code == 409


def test_investment_positions_are_isolated_by_user(test_client: TestClient) -> None:
    owner = register(test_client, "investment-owner@example.com")
    other = register(test_client, "investment-other@example.com")
    created = test_client.post(
        "/api/v1/wealth/investments",
        headers=owner,
        json=position_payload(),
    )
    assert created.status_code == 201
    assert test_client.get("/api/v1/wealth/investments", headers=other).json() == []

    hidden_history = test_client.get(
        f"/api/v1/wealth/investments/{created.json()['id']}/valuations",
        headers=other,
    )
    assert hidden_history.status_code == 404


def test_investment_valuation_limit_is_bounded(test_client: TestClient) -> None:
    headers = register(test_client, "investment-limit@example.com")
    created = test_client.post(
        "/api/v1/wealth/investments",
        headers=headers,
        json=position_payload(),
    )
    response = test_client.get(
        f"/api/v1/wealth/investments/{created.json()['id']}/valuations?limit=500",
        headers=headers,
    )
    assert response.status_code == 422



def test_external_quote_history_is_read_only_and_scoped_to_owner(test_client: TestClient) -> None:
    owner = register(test_client, "quote-history-owner@example.com")
    other = register(test_client, "quote-history-other@example.com")
    created = test_client.post(
        "/api/v1/wealth/investments",
        headers=owner,
        json=position_payload(),
    )
    position_id = created.json()["id"]

    history = test_client.get(
        f"/api/v1/wealth/investments/{position_id}/quote-observations?limit=10",
        headers=owner,
    )
    assert history.status_code == 200
    assert history.json() == []

    hidden = test_client.get(
        f"/api/v1/wealth/investments/{position_id}/quote-observations",
        headers=other,
    )
    assert hidden.status_code == 404


def test_external_quote_history_rejects_invalid_filters(test_client: TestClient) -> None:
    headers = register(test_client, "quote-history-filters@example.com")
    created = test_client.post(
        "/api/v1/wealth/investments",
        headers=headers,
        json=position_payload(),
    )
    position_id = created.json()["id"]

    invalid_limit = test_client.get(
        f"/api/v1/wealth/investments/{position_id}/quote-observations?limit=500",
        headers=headers,
    )
    assert invalid_limit.status_code == 422

    invalid_kind = test_client.get(
        f"/api/v1/wealth/investments/{position_id}/quote-observations?price_kind=unknown",
        headers=headers,
    )
    assert invalid_kind.status_code == 422

    naive_timestamp = test_client.get(
        f"/api/v1/wealth/investments/{position_id}/quote-observations?start_at=2026-12-11T10:00:00",
        headers=headers,
    )
    assert naive_timestamp.status_code == 422
