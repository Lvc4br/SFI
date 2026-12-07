# ruff: noqa: E501
from fastapi.testclient import TestClient


def register(client: TestClient, email: str) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "SenhaTeste123"},
    )
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def create_position(client: TestClient, headers: dict[str, str]) -> str:
    response = client.post(
        "/api/v1/wealth/investments",
        headers=headers,
        json={
            "name": "ETF Brasil",
            "symbol": "BOVA11",
            "asset_type": "etf",
            "market": "B3",
            "currency": "BRL",
            "quantity": "5",
            "tracking_start_date": "2026-12-04",
            "average_cost_unit": "100",
            "current_price_unit": "110",
            "price_date": "2026-12-04",
            "price_source": "Manual",
            "idempotency_key": "instrument-position-create-001",
        },
    )
    assert response.status_code == 201
    return response.json()["id"]


def candidate_payload(**overrides):
    return {
        "provider": "example_feed",
        "provider_instrument_id": "BOVA11.B3",
        "symbol": "bova11",
        "market": "b3",
        "asset_type": "etf",
        "currency": "BRL",
        "match_method": "symbol_market",
        **overrides,
    }


def test_instrument_mapping_requires_explicit_confirmation(test_client: TestClient) -> None:
    headers = register(test_client, "instrument-confirm@example.com")
    position_id = create_position(test_client, headers)
    path = f"/api/v1/wealth/investments/{position_id}/instrument-mappings"

    created = test_client.post(path, headers=headers, json=candidate_payload())
    assert created.status_code == 201
    candidate = created.json()
    assert candidate["status"] == "candidate"
    assert candidate["confirmed_at"] is None

    listed = test_client.get(path, headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    confirmed = test_client.post(
        f"{path}/{candidate['id']}/confirm",
        headers=headers,
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "confirmed"
    assert confirmed.json()["confirmed_at"] is not None

    repeated = test_client.post(
        f"{path}/{candidate['id']}/confirm",
        headers=headers,
    )
    assert repeated.status_code == 409


def test_instrument_mapping_rejects_metadata_mismatch(test_client: TestClient) -> None:
    headers = register(test_client, "instrument-mismatch@example.com")
    position_id = create_position(test_client, headers)
    path = f"/api/v1/wealth/investments/{position_id}/instrument-mappings"
    created = test_client.post(
        path,
        headers=headers,
        json=candidate_payload(currency="USD"),
    )
    assert created.status_code == 201

    confirmed = test_client.post(
        f"{path}/{created.json()['id']}/confirm",
        headers=headers,
    )
    assert confirmed.status_code == 422
    assert "não corresponde" in confirmed.json()["detail"]


def test_instrument_mapping_can_be_rejected_and_keeps_history(test_client: TestClient) -> None:
    headers = register(test_client, "instrument-reject@example.com")
    position_id = create_position(test_client, headers)
    path = f"/api/v1/wealth/investments/{position_id}/instrument-mappings"
    created = test_client.post(path, headers=headers, json=candidate_payload())
    assert created.status_code == 201

    rejected = test_client.post(
        f"{path}/{created.json()['id']}/reject",
        headers=headers,
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "rejected"
    assert rejected.json()["confirmed_at"] is None

    history = test_client.get(path, headers=headers)
    assert [item["status"] for item in history.json()] == ["rejected"]


def test_instrument_mapping_is_tenant_isolated(test_client: TestClient) -> None:
    owner = register(test_client, "instrument-owner@example.com")
    other = register(test_client, "instrument-other@example.com")
    position_id = create_position(test_client, owner)
    path = f"/api/v1/wealth/investments/{position_id}/instrument-mappings"
    created = test_client.post(path, headers=owner, json=candidate_payload())
    assert created.status_code == 201

    assert test_client.get(path, headers=other).status_code == 404
    hidden = test_client.post(
        f"{path}/{created.json()['id']}/confirm",
        headers=other,
    )
    assert hidden.status_code == 404


def test_provider_instrument_identity_cannot_be_reused_in_account(test_client: TestClient) -> None:
    headers = register(test_client, "instrument-duplicate@example.com")
    first_position = create_position(test_client, headers)
    second = test_client.post(
        "/api/v1/wealth/investments",
        headers=headers,
        json={
            "name": "ETF Brasil 2",
            "symbol": "BOVA11",
            "asset_type": "etf",
            "market": "B3",
            "currency": "BRL",
            "quantity": "2",
            "tracking_start_date": "2026-12-04",
            "average_cost_unit": "100",
            "current_price_unit": "110",
            "price_date": "2026-12-04",
            "price_source": "Manual",
            "idempotency_key": "instrument-position-create-002",
        },
    )
    assert second.status_code == 201

    first_path = f"/api/v1/wealth/investments/{first_position}/instrument-mappings"
    second_path = f"/api/v1/wealth/investments/{second.json()['id']}/instrument-mappings"
    assert test_client.post(first_path, headers=headers, json=candidate_payload()).status_code == 201
    duplicate = test_client.post(second_path, headers=headers, json=candidate_payload())
    assert duplicate.status_code == 409
