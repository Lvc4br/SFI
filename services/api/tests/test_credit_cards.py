# ruff: noqa: E501
from fastapi.testclient import TestClient


def register(client: TestClient, email: str) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "SenhaTeste123"},
    )
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def create_account(client: TestClient, headers: dict[str, str], name: str, kind: str) -> str:
    response = client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": name, "account_type": kind},
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_credit_card_requires_owned_credit_account(client: TestClient) -> None:
    headers = register(client, "card-owner@example.com")
    checking_id = create_account(client, headers, "Conta corrente", "checking")
    credit_id = create_account(client, headers, "Cartão principal", "credit")

    payload = {
        "account_id": checking_id,
        "name": "Cartão inválido",
        "credit_limit": "5000.00",
        "closing_day": 10,
        "due_day": 17,
    }
    invalid = client.post("/api/v1/credit-cards", headers=headers, json=payload)
    assert invalid.status_code == 422

    payload["account_id"] = credit_id
    created = client.post("/api/v1/credit-cards", headers=headers, json=payload)
    assert created.status_code == 201
    assert created.json()["account_id"] == credit_id
    assert created.json()["timezone"] == "America/Sao_Paulo"

    duplicate = client.post("/api/v1/credit-cards", headers=headers, json=payload)
    assert duplicate.status_code == 409


def test_credit_cards_are_isolated_between_users(client: TestClient) -> None:
    owner = register(client, "card-private@example.com")
    other = register(client, "card-other@example.com")
    credit_id = create_account(client, owner, "Crédito privado", "credit")
    created = client.post(
        "/api/v1/credit-cards",
        headers=owner,
        json={
            "account_id": credit_id,
            "name": "Cartão privado",
            "credit_limit": "2500.00",
            "closing_day": 5,
            "due_day": 12,
        },
    )
    assert created.status_code == 201
    assert client.get("/api/v1/credit-cards", headers=other).json() == []
    foreign_account = client.post(
        "/api/v1/credit-cards",
        headers=other,
        json={
            "account_id": credit_id,
            "name": "Tentativa",
            "credit_limit": "1000.00",
            "closing_day": 5,
            "due_day": 12,
        },
    )
    assert foreign_account.status_code == 404



def test_installment_purchase_allocates_exact_cents_and_records_one_expense(client: TestClient) -> None:
    headers = register(client, "card-installments@example.com")
    credit_id = create_account(client, headers, "Crédito", "credit")
    category = client.post(
        "/api/v1/finance/categories",
        headers=headers,
        json={"name": "Compras", "category_type": "expense"},
    )
    assert category.status_code == 201
    card = client.post(
        "/api/v1/credit-cards",
        headers=headers,
        json={
            "account_id": credit_id,
            "name": "Cartão de compras",
            "credit_limit": "8000.00",
            "closing_day": 10,
            "due_day": 17,
        },
    )
    assert card.status_code == 201

    payload = {
        "category_id": category.json()["id"],
        "description": "Compra parcelada",
        "total_amount": "100.00",
        "installment_count": 3,
        "occurred_at": "2026-12-05T12:00:00-03:00",
        "idempotency_key": "credit-card-purchase-0001",
    }
    purchase = client.post(
        f"/api/v1/credit-cards/{card.json()['id']}/purchases",
        headers=headers,
        json=payload,
    )
    assert purchase.status_code == 201
    assert [item["amount"] for item in purchase.json()["installments"]] == [
        "33.34",
        "33.33",
        "33.33",
    ]
    assert len({item["invoice_id"] for item in purchase.json()["installments"]}) == 3

    retry = client.post(
        f"/api/v1/credit-cards/{card.json()['id']}/purchases",
        headers=headers,
        json=payload,
    )
    assert retry.status_code == 200
    assert retry.json()["id"] == purchase.json()["id"]

    transactions = client.get(
        "/api/v1/finance/transactions/page?limit=100&offset=0",
        headers=headers,
    )
    assert transactions.status_code == 200
    assert len(transactions.json()["items"]) == 1
    assert transactions.json()["items"][0]["amount"] == "100.00"



def test_invoice_payments_are_partial_and_do_not_duplicate_expense(client: TestClient) -> None:
    headers = register(client, "card-payment@example.com")
    credit_id = create_account(client, headers, "Cartão", "credit")
    bank_id = create_account(client, headers, "Conta corrente", "checking")
    card = client.post(
        "/api/v1/credit-cards",
        headers=headers,
        json={
            "account_id": credit_id,
            "name": "Cartão principal",
            "credit_limit": "5000.00",
            "closing_day": 10,
            "due_day": 17,
        },
    )
    assert card.status_code == 201
    purchase = client.post(
        f"/api/v1/credit-cards/{card.json()['id']}/purchases",
        headers=headers,
        json={
            "description": "Compra à vista",
            "total_amount": "100.00",
            "installment_count": 1,
            "occurred_at": "2026-12-05T12:00:00-03:00",
            "idempotency_key": "card-payment-purchase-001",
        },
    )
    assert purchase.status_code == 201
    invoice_id = purchase.json()["installments"][0]["invoice_id"]

    first = client.post(
        f"/api/v1/credit-cards/{card.json()['id']}/invoices/{invoice_id}/payments",
        headers=headers,
        json={
            "source_account_id": bank_id,
            "amount": "30.00",
            "paid_at": "2026-12-17T12:00:00-03:00",
            "idempotency_key": "card-payment-partial-001",
        },
    )
    assert first.status_code == 201
    invoice = client.get(
        f"/api/v1/credit-cards/{card.json()['id']}/invoices",
        headers=headers,
    )
    assert invoice.json()[0]["status"] == "partially_paid"

    second = client.post(
        f"/api/v1/credit-cards/{card.json()['id']}/invoices/{invoice_id}/payments",
        headers=headers,
        json={
            "source_account_id": bank_id,
            "amount": "70.00",
            "paid_at": "2026-12-18T12:00:00-03:00",
            "idempotency_key": "card-payment-final-001",
        },
    )
    assert second.status_code == 201
    invoice = client.get(
        f"/api/v1/credit-cards/{card.json()['id']}/invoices",
        headers=headers,
    )
    assert invoice.json()[0]["status"] == "paid"

    overpayment = client.post(
        f"/api/v1/credit-cards/{card.json()['id']}/invoices/{invoice_id}/payments",
        headers=headers,
        json={
            "source_account_id": bank_id,
            "amount": "0.01",
            "paid_at": "2026-12-19T12:00:00-03:00",
            "idempotency_key": "card-payment-over-001",
        },
    )
    assert overpayment.status_code == 409

    transactions = client.get(
        "/api/v1/finance/transactions/page?limit=100&offset=0",
        headers=headers,
    )
    assert transactions.status_code == 200
    expenses = [item for item in transactions.json()["items"] if item["transaction_type"] == "expense" and not item["transfer_id"]]
    assert len(expenses) == 1
    assert expenses[0]["amount"] == "100.00"



def test_invoice_payment_reversal_reopens_invoice_and_is_idempotent(client: TestClient) -> None:
    headers = register(client, "card-reversal@example.com")
    credit_id = create_account(client, headers, "Cartão", "credit")
    bank_id = create_account(client, headers, "Conta corrente", "checking")
    card = client.post(
        "/api/v1/credit-cards",
        headers=headers,
        json={
            "account_id": credit_id,
            "name": "Cartão",
            "credit_limit": "1000.00",
            "closing_day": 10,
            "due_day": 17,
        },
    ).json()
    purchase = client.post(
        f"/api/v1/credit-cards/{card['id']}/purchases",
        headers=headers,
        json={
            "description": "Compra",
            "total_amount": "50.00",
            "installment_count": 1,
            "occurred_at": "2026-10-05T12:00:00-03:00",
            "idempotency_key": "card-reversal-purchase-01",
        },
    )
    invoice_id = purchase.json()["installments"][0]["invoice_id"]
    payment = client.post(
        f"/api/v1/credit-cards/{card['id']}/invoices/{invoice_id}/payments",
        headers=headers,
        json={
            "source_account_id": bank_id,
            "amount": "50.00",
            "paid_at": "2026-10-17T12:00:00-03:00",
            "idempotency_key": "card-reversal-payment-01",
        },
    )
    assert payment.status_code == 201
    payment_id = payment.json()["id"]
    generic_reversal = client.post(
        f"/api/v1/finance/transfers/{payment.json()['transfer_id']}/reverse?idempotency_key=generic-card-payment-reversal-001",
        headers=headers,
    )
    assert generic_reversal.status_code == 409

    reversal_path = f"/api/v1/credit-cards/{card['id']}/invoices/{invoice_id}/payments/{payment_id}/reverse"
    reversal = client.post(
        reversal_path,
        headers=headers,
        json={"idempotency_key": "card-reversal-key-0001"},
    )
    assert reversal.status_code == 201
    assert reversal.json()["payment"]["id"] == payment_id

    retry = client.post(
        reversal_path,
        headers=headers,
        json={"idempotency_key": "card-reversal-key-0001"},
    )
    assert retry.status_code == 201
    assert retry.json()["reversal_transfer_id"] == reversal.json()["reversal_transfer_id"]

    invoice = client.get(
        f"/api/v1/credit-cards/{card['id']}/invoices",
        headers=headers,
    )
    assert invoice.json()[0]["status"] == "overdue"
    transfer_history = client.get("/api/v1/finance/transfers?limit=100&offset=0", headers=headers)
    assert transfer_history.status_code == 200
    original_payment_transfer = next(item for item in transfer_history.json() if item["id"] == payment.json()["transfer_id"])
    assert original_payment_transfer["is_reversed"] is True

    second_reversal = client.post(
        reversal_path,
        headers=headers,
        json={"idempotency_key": "card-reversal-key-0002"},
    )
    assert second_reversal.status_code == 409



def test_credit_card_rejects_purchase_above_available_limit(client: TestClient) -> None:
    headers = register(client, "card-limit@example.com")
    credit_id = create_account(client, headers, "Cartão", "credit")
    card = client.post(
        "/api/v1/credit-cards",
        headers=headers,
        json={
            "account_id": credit_id,
            "name": "Limite baixo",
            "credit_limit": "100.00",
            "closing_day": 10,
            "due_day": 17,
        },
    ).json()
    rejected = client.post(
        f"/api/v1/credit-cards/{card['id']}/purchases",
        headers=headers,
        json={
            "description": "Compra acima do limite",
            "total_amount": "100.01",
            "installment_count": 1,
            "occurred_at": "2026-12-05T12:00:00-03:00",
            "idempotency_key": "card-limit-purchase-0001",
        },
    )
    assert rejected.status_code == 422



def test_invoice_overdue_state_is_derived_from_due_date(client: TestClient) -> None:
    headers = register(client, "card-overdue@example.com")
    credit_id = create_account(client, headers, "Cartão", "credit")
    card = client.post(
        "/api/v1/credit-cards",
        headers=headers,
        json={
            "account_id": credit_id,
            "name": "Cartão vencido",
            "credit_limit": "1000.00",
            "closing_day": 10,
            "due_day": 17,
        },
    ).json()
    purchase = client.post(
        f"/api/v1/credit-cards/{card['id']}/purchases",
        headers=headers,
        json={
            "description": "Compra histórica",
            "total_amount": "25.00",
            "installment_count": 1,
            "occurred_at": "2026-10-05T12:00:00-03:00",
            "idempotency_key": "card-overdue-purchase-001",
        },
    )
    assert purchase.status_code == 201
    invoices = client.get(
        f"/api/v1/credit-cards/{card['id']}/invoices",
        headers=headers,
    )
    assert invoices.status_code == 200
    assert invoices.json()[0]["status"] == "overdue"
