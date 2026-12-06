from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient


def register(client: TestClient, email: str) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "SenhaTeste123"},
    )
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def create_product(client: TestClient, headers: dict[str, str], **overrides):
    payload = {
        "name": "Arroz",
        "base_unit": "kg",
        "minimum_quantity": "2.000",
        "location": "Armário",
    }
    payload.update(overrides)
    response = client.post("/api/v1/pantry/products", headers=headers, json=payload)
    assert response.status_code == 201
    return response.json()


def stock_in(
    client: TestClient,
    headers: dict[str, str],
    product_id: str,
    *,
    key: str,
    quantity: str,
    expires_on: str | None,
    occurred_at: str = "2026-12-03T12:00:00+00:00",
):
    return client.post(
        f"/api/v1/pantry/products/{product_id}/stock-in",
        headers=headers,
        json={
            "quantity": quantity,
            "expires_on": expires_on,
            "lot_code": key,
            "unit_cost": "6.2500",
            "note": "Compra de mercado",
            "idempotency_key": key + "-idempotency",
            "occurred_at": occurred_at,
        },
    )


def test_pantry_receipt_fefo_consumption_and_idempotency(test_client: TestClient) -> None:
    headers = register(test_client, "pantry-owner@example.com")
    product = create_product(test_client, headers)
    product_id = product["id"]

    first = stock_in(
        test_client, headers, product_id,
        key="lote-mais-proximo", quantity="1.000", expires_on="2027-01-10",
    )
    assert first.status_code == 200
    first_retry = stock_in(
        test_client, headers, product_id,
        key="lote-mais-proximo", quantity="1.000", expires_on="2027-01-10",
    )
    assert first_retry.status_code == 200
    assert first_retry.json()["current_quantity"] == "1.000"
    first_conflict = stock_in(
        test_client, headers, product_id,
        key="lote-mais-proximo", quantity="1.100", expires_on="2027-01-10",
    )
    assert first_conflict.status_code == 409

    second = stock_in(
        test_client, headers, product_id,
        key="lote-mais-distante", quantity="2.000", expires_on="2027-02-10",
    )
    assert second.status_code == 200
    assert second.json()["current_quantity"] == "3.000"
    assert second.json()["available_quantity"] == "3.000"
    assert second.json()["low_stock"] is False

    consume_payload = {
        "quantity": "1.500",
        "note": "Preparo do almoço",
        "idempotency_key": "pantry-consume-fefo-0001",
        "occurred_at": "2026-12-03T13:00:00+00:00",
    }
    consumed = test_client.post(
        f"/api/v1/pantry/products/{product_id}/stock-out",
        headers=headers,
        json=consume_payload,
    )
    assert consumed.status_code == 200
    assert consumed.json()["current_quantity"] == "1.500"
    assert consumed.json()["available_quantity"] == "1.500"
    assert consumed.json()["low_stock"] is True
    assert [lot["quantity_remaining"] for lot in consumed.json()["lots"]] == [
        "0.000", "1.500"
    ]

    retry = test_client.post(
        f"/api/v1/pantry/products/{product_id}/stock-out",
        headers=headers,
        json=consume_payload,
    )
    assert retry.status_code == 200
    assert retry.json()["current_quantity"] == "1.500"

    conflict = test_client.post(
        f"/api/v1/pantry/products/{product_id}/stock-out",
        headers=headers,
        json={**consume_payload, "quantity": "1.000"},
    )
    assert conflict.status_code == 409

    operations = test_client.get(
        f"/api/v1/pantry/products/{product_id}/operations", headers=headers
    )
    assert operations.status_code == 200
    assert len(operations.json()) == 3
    assert sum(len(item["movements"]) for item in operations.json()) == 4


def test_expired_stock_is_visible_but_never_consumed(test_client: TestClient) -> None:
    headers = register(test_client, "pantry-expiry@example.com")
    product = create_product(test_client, headers, name="Leite", base_unit="l")
    product_id = product["id"]
    expired = stock_in(
        test_client, headers, product_id,
        key="lote-vencido", quantity="1.000", expires_on="2026-12-02",
    )
    assert expired.status_code == 200
    valid = stock_in(
        test_client, headers, product_id,
        key="lote-valido", quantity="1.000", expires_on="2027-01-10",
    )
    assert valid.status_code == 200
    assert valid.json()["current_quantity"] == "2.000"
    assert valid.json()["available_quantity"] == "1.000"
    assert valid.json()["expired_quantity"] == "1.000"

    blocked = test_client.post(
        f"/api/v1/pantry/products/{product_id}/stock-out",
        headers=headers,
        json={
            "quantity": "1.500",
            "idempotency_key": "pantry-consume-expired-0001",
            "occurred_at": "2026-12-03T13:00:00+00:00",
        },
    )
    assert blocked.status_code == 409

    excessive_disposal = test_client.post(
        f"/api/v1/pantry/products/{product_id}/discard-expired",
        headers=headers,
        json={
            "quantity": "1.100",
            "idempotency_key": "pantry-discard-too-much-0001",
            "occurred_at": "2026-12-03T14:00:00+00:00",
        },
    )
    assert excessive_disposal.status_code == 409

    disposal_payload = {
        "quantity": "1.000",
        "note": "Descarte por vencimento",
        "idempotency_key": "pantry-discard-expired-0001",
        "occurred_at": "2026-12-03T14:05:00+00:00",
    }
    discarded = test_client.post(
        f"/api/v1/pantry/products/{product_id}/discard-expired",
        headers=headers,
        json=disposal_payload,
    )
    assert discarded.status_code == 200
    assert discarded.json()["current_quantity"] == "1.000"
    assert discarded.json()["available_quantity"] == "1.000"
    assert discarded.json()["expired_quantity"] == "0.000"

    retry = test_client.post(
        f"/api/v1/pantry/products/{product_id}/discard-expired",
        headers=headers,
        json=disposal_payload,
    )
    assert retry.status_code == 200
    assert retry.json()["current_quantity"] == "1.000"

    operations = test_client.get(
        f"/api/v1/pantry/products/{product_id}/operations", headers=headers
    )
    assert operations.status_code == 200
    assert len(operations.json()) == 3
    assert operations.json()[0]["operation_type"] == "discard"
    assert operations.json()[0]["movements"][0]["quantity_delta"] == "-1.000"


def test_pantry_product_and_stock_are_tenant_isolated(test_client: TestClient) -> None:
    owner = register(test_client, "pantry-private-owner@example.com")
    other = register(test_client, "pantry-private-other@example.com")
    product = create_product(test_client, owner, name="Feijão")
    received = stock_in(
        test_client, owner, product["id"],
        key="lote-privado", quantity="4.000", expires_on=None,
    )
    assert received.status_code == 200

    hidden = test_client.post(
        f"/api/v1/pantry/products/{product['id']}/stock-out",
        headers=other,
        json={
            "quantity": "1.000",
            "idempotency_key": "pantry-foreign-consume-0001",
            "occurred_at": "2026-12-03T13:00:00+00:00",
        },
    )
    assert hidden.status_code == 404
    assert test_client.get("/api/v1/pantry/products", headers=other).json() == []



def test_pantry_expiry_alerts_are_local_and_windowed(test_client: TestClient) -> None:
    owner = register(test_client, "pantry-alert-owner@example.com")
    other = register(test_client, "pantry-alert-other@example.com")
    expired_product = create_product(test_client, owner, name="Leite vencido", base_unit="l")
    soon_product = create_product(test_client, owner, name="Pão", base_unit="un")
    later_product = create_product(test_client, owner, name="Macarrão", base_unit="kg")

    today = datetime.now(UTC).date()
    assert stock_in(
        test_client, owner, expired_product["id"],
        key="alert-expired-lot", quantity="1.000", expires_on=(today - timedelta(days=1)).isoformat(),
    ).status_code == 200
    assert stock_in(
        test_client, owner, soon_product["id"],
        key="alert-soon-lot", quantity="2.000", expires_on=(today + timedelta(days=17)).isoformat(),
    ).status_code == 200
    assert stock_in(
        test_client, owner, later_product["id"],
        key="alert-later-lot", quantity="3.000", expires_on=(today + timedelta(days=60)).isoformat(),
    ).status_code == 200

    alerts = test_client.get("/api/v1/pantry/alerts?days=30", headers=owner)
    assert alerts.status_code == 200
    assert [item["product_name"] for item in alerts.json()] == [
        "Leite vencido",
        "Pão",
    ]
    assert [item["status"] for item in alerts.json()] == ["expired", "expiring"]
    assert [item["days_until_expiry"] for item in alerts.json()] == [-1, 17]

    hidden = test_client.get("/api/v1/pantry/alerts?days=30", headers=other)
    assert hidden.status_code == 200
    assert hidden.json() == []
    invalid_window = test_client.get("/api/v1/pantry/alerts?days=0", headers=owner)
    assert invalid_window.status_code == 422



def test_pantry_adjustments_are_signed_audited_and_idempotent(test_client: TestClient) -> None:
    headers = register(test_client, "pantry-adjustments@example.com")
    product = create_product(
        test_client, headers, name="Café", base_unit="kg", minimum_quantity="2.000"
    )
    product_id = product["id"]
    received = stock_in(
        test_client, headers, product_id,
        key="adjustment-original-lot", quantity="1.000", expires_on="2027-01-10",
    )
    assert received.status_code == 200

    zero_adjustment = test_client.post(
        f"/api/v1/pantry/products/{product_id}/adjustments",
        headers=headers,
        json={
            "quantity_delta": "0",
            "reason": "Variação zero inválida",
            "idempotency_key": "pantry-adjust-zero-0001",
            "occurred_at": "2026-12-03T14:55:00+00:00",
        },
    )
    assert zero_adjustment.status_code == 422

    positive_payload = {
        "quantity_delta": "2.000",
        "reason": "Contagem física adicional",
        "idempotency_key": "pantry-adjust-positive-0001",
        "occurred_at": "2026-12-03T15:00:00+00:00",
    }
    positive = test_client.post(
        f"/api/v1/pantry/products/{product_id}/adjustments",
        headers=headers,
        json=positive_payload,
    )
    assert positive.status_code == 200
    assert positive.json()["current_quantity"] == "3.000"
    assert positive.json()["available_quantity"] == "3.000"

    negative_payload = {
        "quantity_delta": "-1.500",
        "reason": "Correção após inventário",
        "idempotency_key": "pantry-adjust-negative-0001",
        "occurred_at": "2026-12-03T15:10:00+00:00",
    }
    negative = test_client.post(
        f"/api/v1/pantry/products/{product_id}/adjustments",
        headers=headers,
        json=negative_payload,
    )
    assert negative.status_code == 200
    assert negative.json()["current_quantity"] == "1.500"
    assert negative.json()["low_stock"] is True

    retry = test_client.post(
        f"/api/v1/pantry/products/{product_id}/adjustments",
        headers=headers,
        json=negative_payload,
    )
    assert retry.status_code == 200
    assert retry.json()["current_quantity"] == "1.500"

    conflict = test_client.post(
        f"/api/v1/pantry/products/{product_id}/adjustments",
        headers=headers,
        json={**negative_payload, "quantity_delta": "-1.000"},
    )
    assert conflict.status_code == 409

    excessive = test_client.post(
        f"/api/v1/pantry/products/{product_id}/adjustments",
        headers=headers,
        json={
            "quantity_delta": "-2.000",
            "reason": "Ajuste maior que o saldo",
            "idempotency_key": "pantry-adjust-excessive-0001",
            "occurred_at": "2026-12-03T15:20:00+00:00",
        },
    )
    assert excessive.status_code == 409

    operations = test_client.get(
        f"/api/v1/pantry/products/{product_id}/operations", headers=headers
    )
    assert operations.status_code == 200
    assert len(operations.json()) == 3
    assert [item["operation_type"] for item in operations.json()] == [
        "adjustment", "adjustment", "in"
    ]
    assert operations.json()[0]["quantity"] == "1.500"
    assert sum(len(item["movements"]) for item in operations.json()) == 4



def test_pantry_converts_compatible_units_and_preserves_input_unit(test_client: TestClient) -> None:
    headers = register(test_client, "pantry-unit-conversion@example.com")
    rice = create_product(
        test_client, headers, name="Arroz", base_unit="kg", minimum_quantity="0.100"
    )
    received = test_client.post(
        f"/api/v1/pantry/products/{rice['id']}/stock-in",
        headers=headers,
        json={
            "quantity": "500.000",
            "unit": "g",
            "expires_on": "2027-01-10",
            "idempotency_key": "pantry-convert-receive-0001",
            "occurred_at": "2026-12-03T16:00:00+00:00",
        },
    )
    assert received.status_code == 200
    assert received.json()["current_quantity"] == "0.500"
    assert received.json()["lots"][0]["quantity_remaining"] == "0.500"

    incompatible = test_client.post(
        f"/api/v1/pantry/products/{rice['id']}/stock-in",
        headers=headers,
        json={
            "quantity": "1.000",
            "unit": "l",
            "idempotency_key": "pantry-convert-invalid-0001",
            "occurred_at": "2026-12-03T16:05:00+00:00",
        },
    )
    assert incompatible.status_code == 422

    too_precise = test_client.post(
        f"/api/v1/pantry/products/{rice['id']}/stock-in",
        headers=headers,
        json={
            "quantity": "0.500",
            "unit": "g",
            "idempotency_key": "pantry-convert-precision-0001",
            "occurred_at": "2026-12-03T16:06:00+00:00",
        },
    )
    assert too_precise.status_code == 422

    consumed = test_client.post(
        f"/api/v1/pantry/products/{rice['id']}/stock-out",
        headers=headers,
        json={
            "quantity": "250.000",
            "unit": "g",
            "idempotency_key": "pantry-convert-consume-0001",
            "occurred_at": "2026-12-03T16:10:00+00:00",
        },
    )
    assert consumed.status_code == 200
    assert consumed.json()["current_quantity"] == "0.250"

    adjustment = test_client.post(
        f"/api/v1/pantry/products/{rice['id']}/adjustments",
        headers=headers,
        json={
            "quantity_delta": "-100.000",
            "unit": "g",
            "reason": "Ajuste em gramas",
            "idempotency_key": "pantry-convert-adjust-0001",
            "occurred_at": "2026-12-03T16:12:00+00:00",
        },
    )
    assert adjustment.status_code == 200
    assert adjustment.json()["current_quantity"] == "0.150"

    operations = test_client.get(
        f"/api/v1/pantry/products/{rice['id']}/operations", headers=headers
    )
    assert operations.status_code == 200
    assert operations.json()[0]["quantity"] == "0.100"
    assert operations.json()[0]["input_quantity"] == "100.000"
    assert operations.json()[0]["input_unit"] == "g"
    assert operations.json()[1]["quantity"] == "0.250"
    assert operations.json()[1]["input_quantity"] == "250.000"
    assert operations.json()[1]["input_unit"] == "g"
    assert operations.json()[2]["quantity"] == "0.500"
    assert operations.json()[2]["input_quantity"] == "500.000"
    assert operations.json()[2]["input_unit"] == "g"

    milk = create_product(test_client, headers, name="Leite", base_unit="ml")
    volume = test_client.post(
        f"/api/v1/pantry/products/{milk['id']}/stock-in",
        headers=headers,
        json={
            "quantity": "1.500",
            "unit": "l",
            "idempotency_key": "pantry-convert-volume-0001",
            "occurred_at": "2026-12-03T16:15:00+00:00",
        },
    )
    assert volume.status_code == 200
    assert volume.json()["current_quantity"] == "1500.000"



def test_pantry_notification_preferences_are_user_scoped_and_validated(
    test_client: TestClient,
) -> None:
    owner = register(test_client, "pantry-preferences-owner@example.com")
    other = register(test_client, "pantry-preferences-other@example.com")

    defaults = test_client.get(
        "/api/v1/pantry/notification-preferences",
        headers=owner,
    )
    assert defaults.status_code == 200
    assert defaults.json()["expiry_window_days"] == 30
    assert defaults.json()["consumption_window_days"] == 30
    assert defaults.json()["low_stock_enabled"] is True

    updated = test_client.put(
        "/api/v1/pantry/notification-preferences",
        headers=owner,
        json={
            "low_stock_enabled": False,
            "expiry_enabled": True,
            "restock_enabled": False,
            "expiry_window_days": 14,
            "consumption_window_days": 60,
            "lead_time_days": 5,
            "target_stock_days": 21,
        },
    )
    assert updated.status_code == 200
    assert updated.json()["low_stock_enabled"] is False
    assert updated.json()["expiry_window_days"] == 14
    assert updated.json()["consumption_window_days"] == 60

    invalid = test_client.put(
        "/api/v1/pantry/notification-preferences",
        headers=owner,
        json={
            "low_stock_enabled": True,
            "expiry_enabled": True,
            "restock_enabled": True,
            "expiry_window_days": 0,
            "consumption_window_days": 30,
            "lead_time_days": 7,
            "target_stock_days": 30,
        },
    )
    assert invalid.status_code == 422

    other_defaults = test_client.get(
        "/api/v1/pantry/notification-preferences",
        headers=other,
    )
    assert other_defaults.status_code == 200
    assert other_defaults.json()["low_stock_enabled"] is True
    assert other_defaults.json()["expiry_window_days"] == 30


def test_restock_estimates_use_consumption_and_exclude_other_users(
    test_client: TestClient,
) -> None:
    headers = register(test_client, "pantry-restock-owner@example.com")
    other = register(test_client, "pantry-restock-other@example.com")
    product = create_product(
        test_client,
        headers,
        name="Feijão",
        minimum_quantity="2.000",
    )
    foreign_product = create_product(
        test_client,
        other,
        name="Arroz de outra conta",
        minimum_quantity="1.000",
    )
    now = datetime.now(UTC)
    stock = stock_in(
        test_client,
        headers,
        product["id"],
        key="restock-lot",
        quantity="20.000",
        expires_on=None,
        occurred_at=now.isoformat(),
    )
    assert stock.status_code == 200

    for index in range(2):
        consumed = test_client.post(
            f"/api/v1/pantry/products/{product['id']}/stock-out",
            headers=headers,
            json={
                "quantity": "2.000",
                "unit": "kg",
                "note": "Consumo de teste",
                "idempotency_key": f"restock-consume-key-{index:02d}",
                "occurred_at": (now + timedelta(seconds=index + 1)).isoformat(),
            },
        )
        assert consumed.status_code == 200

    preferences = test_client.put(
        "/api/v1/pantry/notification-preferences",
        headers=headers,
        json={
            "low_stock_enabled": True,
            "expiry_enabled": True,
            "restock_enabled": True,
            "expiry_window_days": 20,
            "consumption_window_days": 30,
            "lead_time_days": 2,
            "target_stock_days": 7,
        },
    )
    assert preferences.status_code == 200

    estimates = test_client.get(
        "/api/v1/pantry/restock-estimates",
        headers=headers,
    )
    assert estimates.status_code == 200
    assert len(estimates.json()) == 1
    estimate = estimates.json()[0]
    assert estimate["product_id"] == product["id"]
    assert estimate["available_quantity"] == "16.000"
    assert estimate["average_daily_consumption"] == "4.000"
    assert estimate["consumption_operations"] == 2
    assert estimate["days_until_stockout"] == "4.0"
    assert estimate["recommended_quantity"] == "20.000"
    assert estimate["lead_time_days"] == 2
    assert estimate["target_stock_days"] == 7
    assert estimate["status"] == "upcoming"
    assert foreign_product["id"] != estimate["product_id"]
