from datetime import UTC, datetime, time, timedelta

import pytest
from fastapi.testclient import TestClient
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st


@pytest.fixture
def client(test_client):
    return test_client


def register(client: TestClient, email: str) -> str:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "SenhaTeste123"},
    )
    assert response.status_code == 201
    return response.json()["access_token"]


def test_account_category_and_transaction_flow(client):
    token = register(client, "owner@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    account = client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Conta principal", "account_type": "checking", "opening_balance": "1000.00"},
    )
    assert account.status_code == 201
    account_id = account.json()["id"]

    category = client.post(
        "/api/v1/finance/categories",
        headers=headers,
        json={"name": "Moradia", "category_type": "expense"},
    )
    assert category.status_code == 201

    transaction = client.post(
        "/api/v1/finance/transactions",
        headers=headers,
        json={
            "account_id": account_id,
            "category_id": category.json()["id"],
            "transaction_type": "expense",
            "amount": "125.90",
            "description": "Conta de energia",
            "occurred_at": datetime.now(UTC).isoformat(),
            "idempotency_key": "finance-test-key-0001",
        },
    )
    assert transaction.status_code == 201
    assert transaction.json()["amount"] == "125.90"
    assert transaction.json()["currency"] == "BRL"

    listing = client.get("/api/v1/finance/transactions", headers=headers)
    assert listing.status_code == 200
    assert len(listing.json()) == 1


def test_financial_data_is_isolated_between_users(client):
    owner_token = register(client, "owner2@example.com")
    other_token = register(client, "other@example.com")

    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    other_headers = {"Authorization": f"Bearer {other_token}"}

    account = client.post(
        "/api/v1/finance/accounts",
        headers=owner_headers,
        json={"name": "Conta privada", "account_type": "checking"},
    )
    account_id = account.json()["id"]

    assert client.get("/api/v1/finance/accounts", headers=other_headers).json() == []
    foreign_transaction = client.post(
        "/api/v1/finance/transactions",
        headers=other_headers,
        json={
            "account_id": account_id,
            "transaction_type": "expense",
            "amount": "1.00",
            "description": "Tentativa de acesso",
            "idempotency_key": "foreign-user-key-001",
        },
    )
    assert foreign_transaction.status_code == 404


def test_transactions_return_original_result_for_idempotent_retries(client):
    token = register(client, "idem@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    account = client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Carteira", "account_type": "cash"},
    )
    payload = {
        "account_id": account.json()["id"],
        "transaction_type": "income",
        "amount": "250.00",
        "description": "Pagamento",
        "occurred_at": "2026-11-01T12:00:00-03:00",
        "idempotency_key": "same-key-finance-0001",
    }
    first = client.post("/api/v1/finance/transactions", headers=headers, json=payload)
    second = client.post("/api/v1/finance/transactions", headers=headers, json=payload)
    assert first.status_code == 201
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]

    conflicting = client.post(
        "/api/v1/finance/transactions",
        headers=headers,
        json={**payload, "amount": "300.00"},
    )
    assert conflicting.status_code == 409


def test_transactions_are_append_only(client):
    token = register(client, "append@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    account = client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Conta", "account_type": "checking"},
    )
    created = client.post(
        "/api/v1/finance/transactions",
        headers=headers,
        json={
            "account_id": account.json()["id"],
            "transaction_type": "income",
            "amount": "300.00",
            "description": "Salário",
            "idempotency_key": "append-only-key-0001",
        },
    )
    assert created.status_code == 201
    assert client.patch(
        f"/api/v1/finance/transactions/{created.json()['id']}",
        headers=headers,
        json={"amount": "999.99"},
    ).status_code == 404


def test_account_balance_and_summary_are_calculated_with_decimal(client):
    token = register(client, "summary@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    account = client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Conta principal", "account_type": "checking", "opening_balance": "1000.00"},
    )
    account_id = account.json()["id"]
    category = client.post(
        "/api/v1/finance/categories",
        headers=headers,
        json={"name": "Mercado", "category_type": "expense"},
    )
    for transaction_type, amount, key in [
        ("income", "250.10", "summary-income-key-0001"),
        ("expense", "49.99", "summary-expense-key-0001"),
    ]:
        response = client.post(
            "/api/v1/finance/transactions",
            headers=headers,
            json={
                "account_id": account_id,
                "category_id": category.json()["id"] if transaction_type == "expense" else None,
                "transaction_type": transaction_type,
                "amount": amount,
                "description": "Movimentação de teste",
                "occurred_at": "2026-11-10T12:00:00+00:00",
                "idempotency_key": key,
            },
        )
        assert response.status_code == 201

    balance = client.get(f"/api/v1/finance/accounts/{account_id}/balance", headers=headers)
    assert balance.status_code == 200
    assert balance.json()["balance"] == "1200.11"
    assert balance.json()["balance_kind"] == "available_balance"

    summary = client.get(
        "/api/v1/finance/summary?start_date=2026-11-01&end_date=2026-11-30",
        headers=headers,
    )
    assert summary.status_code == 200
    assert summary.json()["totals_by_currency"] == [
        {
            "currency": "BRL",
            "income_total": "250.10",
            "expense_total": "49.99",
            "net_flow": "200.11",
        }
    ]
    assert summary.json()["spending_by_category"][0]["amount"] == "49.99"


def test_credit_balance_is_reported_as_used_credit_not_cash(client):
    token = register(client, "credit-summary@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    account = client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Cartão", "account_type": "credit"},
    )
    transaction = client.post(
        "/api/v1/finance/transactions",
        headers=headers,
        json={
            "account_id": account.json()["id"],
            "transaction_type": "expense",
            "amount": "89.90",
            "description": "Compra no cartão",
            "idempotency_key": "credit-summary-key-0001",
        },
    )
    assert transaction.status_code == 201
    balance = client.get(
        f"/api/v1/finance/accounts/{account.json()['id']}/balance",
        headers=headers,
    )
    assert balance.status_code == 200
    assert balance.json()["balance"] == "89.90"
    assert balance.json()["balance_kind"] == "credit_used"


def test_summary_rejects_invalid_period(client):
    token = register(client, "period@example.com")
    response = client.get(
        "/api/v1/finance/summary?start_date=2026-12-01&end_date=2026-11-01",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 422


def test_monthly_budget_tracks_spending_and_remaining_amount(client):
    token = register(client, "budget@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    account = client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Conta", "account_type": "checking"},
    )
    category = client.post(
        "/api/v1/finance/categories",
        headers=headers,
        json={"name": "Mercado", "category_type": "expense"},
    )
    transaction = client.post(
        "/api/v1/finance/transactions",
        headers=headers,
        json={
            "account_id": account.json()["id"],
            "category_id": category.json()["id"],
            "transaction_type": "expense",
            "amount": "125.50",
            "description": "Compra mensal",
            "occurred_at": "2026-11-10T12:00:00+00:00",
            "idempotency_key": "budget-expense-key-0001",
        },
    )
    assert transaction.status_code == 201

    budget = client.post(
        "/api/v1/finance/budgets",
        headers=headers,
        json={
            "category_id": category.json()["id"],
            "period": "2026-11",
            "limit_amount": "200.00",
        },
    )
    assert budget.status_code == 201
    assert budget.json()["spent_amount"] == "125.50"
    assert budget.json()["remaining_amount"] == "74.50"
    assert budget.json()["usage_percent"] == "62.75"
    assert budget.json()["status"] == "within_limit"

    listing = client.get("/api/v1/finance/budgets?period=2026-11", headers=headers)
    assert listing.status_code == 200
    assert len(listing.json()) == 1


def test_monthly_budget_enforces_category_ownership_and_uniqueness(client):
    token = register(client, "budget-owner@example.com")
    other_token = register(client, "budget-other@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    other_headers = {"Authorization": f"Bearer {other_token}"}
    category = client.post(
        "/api/v1/finance/categories",
        headers=headers,
        json={"name": "Transporte", "category_type": "expense"},
    )
    payload = {
        "category_id": category.json()["id"],
        "period": "2026-11",
        "limit_amount": "300.00",
    }
    foreign_budget = client.post(
        "/api/v1/finance/budgets", headers=other_headers, json=payload
    )
    assert foreign_budget.status_code == 404
    assert client.post("/api/v1/finance/budgets", headers=headers, json=payload).status_code == 201
    assert client.post("/api/v1/finance/budgets", headers=headers, json=payload).status_code == 409
    assert client.get("/api/v1/finance/budgets?period=2026-11", headers=other_headers).json() == []


def test_transfer_moves_value_between_accounts_without_creating_net_income(client):
    token = register(client, "transfer@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    source = client.post(
        "/api/v1/finance/accounts", headers=headers,
        json={"name": "Conta origem", "account_type": "checking", "opening_balance": "500.00"},
    )
    destination = client.post(
        "/api/v1/finance/accounts", headers=headers,
        json={"name": "Conta destino", "account_type": "savings"},
    )
    payload = {
        "source_account_id": source.json()["id"],
        "destination_account_id": destination.json()["id"],
        "amount": "125.75",
        "description": "Reserva",
        "occurred_at": "2026-11-10T12:00:00+00:00",
        "idempotency_key": "transfer-test-key-0001",
    }
    transfer = client.post("/api/v1/finance/transfers", headers=headers, json=payload)
    assert transfer.status_code == 201
    assert transfer.json()["amount"] == "125.75"
    source_balance = client.get(
        f"/api/v1/finance/accounts/{source.json()['id']}/balance", headers=headers
    )
    destination_balance = client.get(
        f"/api/v1/finance/accounts/{destination.json()['id']}/balance", headers=headers
    )
    assert source_balance.json()["balance"] == "374.25"
    assert destination_balance.json()["balance"] == "125.75"
    summary = client.get(
        "/api/v1/finance/summary?start_date=2026-11-01&end_date=2026-11-30",
        headers=headers,
    )
    assert summary.status_code == 200
    assert summary.json()["totals_by_currency"] == []


def test_transfer_rejects_foreign_accounts_and_duplicate_keys(client):
    token = register(client, "transfer-owner@example.com")
    other_token = register(client, "transfer-other@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    other_headers = {"Authorization": f"Bearer {other_token}"}
    source = client.post(
        "/api/v1/finance/accounts", headers=headers,
        json={"name": "Origem", "account_type": "checking"},
    )
    foreign = client.post(
        "/api/v1/finance/accounts", headers=other_headers,
        json={"name": "Alheia", "account_type": "checking"},
    )
    payload = {
        "source_account_id": source.json()["id"],
        "destination_account_id": foreign.json()["id"],
        "amount": "10.00",
        "description": "Teste",
        "occurred_at": "2026-11-01T12:00:00-03:00",
        "idempotency_key": "transfer-owner-key-001",
    }
    foreign_transfer = client.post(
        "/api/v1/finance/transfers", headers=headers, json=payload
    )
    assert foreign_transfer.status_code == 404
    own_destination = client.post(
        "/api/v1/finance/accounts", headers=headers,
        json={"name": "Destino", "account_type": "checking"},
    )
    payload["destination_account_id"] = own_destination.json()["id"]
    first_transfer = client.post(
        "/api/v1/finance/transfers", headers=headers, json=payload
    )
    assert first_transfer.status_code == 201
    duplicate_transfer = client.post(
        "/api/v1/finance/transfers", headers=headers, json=payload
    )
    assert duplicate_transfer.status_code == 200
    assert duplicate_transfer.json()["id"] == first_transfer.json()["id"]

    conflicting_transfer = client.post(
        "/api/v1/finance/transfers",
        headers=headers,
        json={**payload, "amount": "15.00"},
    )
    assert conflicting_transfer.status_code == 409


def test_transaction_reversal_is_compensating_and_cannot_be_repeated(client):
    token = register(client, "reversal@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    account = client.post(
        "/api/v1/finance/accounts", headers=headers,
        json={"name": "Conta", "account_type": "checking"},
    )
    original = client.post(
        "/api/v1/finance/transactions", headers=headers,
        json={
            "account_id": account.json()["id"],
            "transaction_type": "expense",
            "amount": "42.90",
            "description": "Compra",
            "idempotency_key": "reversal-original-key-01",
        },
    )
    assert original.status_code == 201
    reversal = client.post(
        f"/api/v1/finance/transactions/{original.json()['id']}/reverse",
        headers=headers,
        params={"idempotency_key": "reversal-compensate-key-01"},
    )
    assert reversal.status_code == 201
    assert reversal.json()["reversal_transaction"]["transaction_type"] == "income"
    assert reversal.json()["reversal_transaction"]["amount"] == "42.90"
    retry = client.post(
        f"/api/v1/finance/transactions/{original.json()['id']}/reverse",
        headers=headers,
        params={"idempotency_key": "reversal-compensate-key-01"},
    )
    assert retry.status_code == 200
    assert (
        retry.json()["reversal_transaction"]["id"]
        == reversal.json()["reversal_transaction"]["id"]
    )

    repeated = client.post(
        f"/api/v1/finance/transactions/{original.json()['id']}/reverse",
        headers=headers,
        params={"idempotency_key": "reversal-compensate-key-02"},
    )
    assert repeated.status_code == 409
    listing = client.get("/api/v1/finance/transactions", headers=headers)
    assert len(listing.json()) == 2


def test_reversal_rejects_transactions_owned_by_another_user(client):
    token = register(client, "reversal-owner@example.com")
    other_token = register(client, "reversal-other@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    other_headers = {"Authorization": f"Bearer {other_token}"}
    account = client.post(
        "/api/v1/finance/accounts", headers=headers,
        json={"name": "Conta", "account_type": "checking"},
    )
    original = client.post(
        "/api/v1/finance/transactions", headers=headers,
        json={
            "account_id": account.json()["id"],
            "transaction_type": "income",
            "amount": "20.00",
            "description": "Crédito",
            "idempotency_key": "reversal-foreign-original",
        },
    )
    response = client.post(
        f"/api/v1/finance/transactions/{original.json()['id']}/reverse",
        headers=other_headers,
        params={"idempotency_key": "reversal-foreign-attempt"},
    )
    assert response.status_code == 404


def test_compensating_transaction_cannot_be_reversed_again(client):
    token = register(client, "double-reversal@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    account = client.post(
        "/api/v1/finance/accounts", headers=headers,
        json={"name": "Conta", "account_type": "checking"},
    )
    original = client.post(
        "/api/v1/finance/transactions", headers=headers,
        json={
            "account_id": account.json()["id"],
            "transaction_type": "expense",
            "amount": "15.00",
            "description": "Despesa original",
            "idempotency_key": "double-reverse-original-001",
        },
    )
    reversal = client.post(
        f"/api/v1/finance/transactions/{original.json()['id']}/reverse",
        headers=headers,
        params={"idempotency_key": "double-reverse-first-001"},
    )
    reversal_id = reversal.json()["reversal_transaction"]["id"]
    second_reversal = client.post(
        f"/api/v1/finance/transactions/{reversal_id}/reverse",
        headers=headers,
        params={"idempotency_key": "double-reverse-second-001"},
    )
    assert second_reversal.status_code == 422


def test_summary_keeps_historical_reversals_and_offers_adjusted_view(client):
    token = register(client, "summary-ledger@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    today = datetime.now(UTC).date()
    period_start = today.replace(day=1)
    occurred_at = datetime.now(UTC).isoformat()
    source = client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Conta principal", "account_type": "checking"},
    )
    destination = client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Poupança", "account_type": "savings"},
    )
    income = client.post(
        "/api/v1/finance/transactions",
        headers=headers,
        json={
            "account_id": source.json()["id"],
            "transaction_type": "income",
            "amount": "100.00",
            "description": "Receita real",
            "occurred_at": occurred_at,
            "idempotency_key": "summary-ledger-income-001",
        },
    )
    expense = client.post(
        "/api/v1/finance/transactions",
        headers=headers,
        json={
            "account_id": source.json()["id"],
            "transaction_type": "expense",
            "amount": "25.00",
            "description": "Despesa corrigida",
            "occurred_at": occurred_at,
            "idempotency_key": "summary-ledger-expense-001",
        },
    )
    assert income.status_code == 201
    assert expense.status_code == 201
    transfer = client.post(
        "/api/v1/finance/transfers",
        headers=headers,
        json={
            "source_account_id": source.json()["id"],
            "destination_account_id": destination.json()["id"],
            "amount": "40.00",
            "description": "Reserva",
            "occurred_at": occurred_at,
            "idempotency_key": "summary-ledger-transfer-001",
        },
    )
    assert transfer.status_code == 201
    reversal = client.post(
        f"/api/v1/finance/transactions/{expense.json()['id']}/reverse",
        headers=headers,
        params={"idempotency_key": "summary-ledger-reversal-001"},
    )
    assert reversal.status_code == 201

    summary = client.get(
        "/api/v1/finance/summary"
        f"?start_date={period_start.isoformat()}&end_date={today.isoformat()}",
        headers=headers,
    )
    assert summary.status_code == 200
    assert summary.json()["reporting_basis"] == "historical"
    assert summary.json()["totals_by_currency"] == [
        {
            "currency": "BRL",
            "income_total": "125.00",
            "expense_total": "25.00",
            "net_flow": "100.00",
        }
    ]

    adjusted = client.get(
        "/api/v1/finance/summary"
        f"?start_date={period_start.isoformat()}&end_date={today.isoformat()}&basis=adjusted",
        headers=headers,
    )
    assert adjusted.status_code == 200
    assert adjusted.json()["reporting_basis"] == "adjusted"
    assert adjusted.json()["totals_by_currency"] == [
        {
            "currency": "BRL",
            "income_total": "100.00",
            "expense_total": "0.00",
            "net_flow": "100.00",
        }
    ]


def test_summary_and_budget_use_local_timezone_day_boundaries(client):
    token = register(client, "timezone-finance@example.com")
    headers = {
        "Authorization": f"Bearer {token}",
        "X-Timezone": "America/Sao_Paulo",
    }
    account = client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Conta", "account_type": "checking"},
    )
    category = client.post(
        "/api/v1/finance/categories",
        headers=headers,
        json={"name": "Mercado", "category_type": "expense"},
    )
    assert account.status_code == 201
    assert category.status_code == 201

    entries = [
        ("2026-11-01T02:30:00+00:00", "10.00", "timezone-before-start-001-001"),
        ("2026-11-01T03:00:00+00:00", "30.00", "timezone-start-boundary-001"),
        ("2026-12-01T02:59:59+00:00", "50.00", "timezone-end-boundary-001"),
        ("2026-12-01T03:00:00+00:00", "20.00", "timezone-after-end-001"),
    ]
    for occurred_at, amount, key in entries:
        response = client.post(
            "/api/v1/finance/transactions",
            headers=headers,
            json={
                "account_id": account.json()["id"],
                "category_id": category.json()["id"],
                "transaction_type": "expense",
                "amount": amount,
                "description": "Despesa de teste de fuso",
                "occurred_at": occurred_at,
                "idempotency_key": key,
            },
        )
        assert response.status_code == 201

    summary = client.get(
        "/api/v1/finance/summary?start_date=2026-11-01&end_date=2026-11-30",
        headers=headers,
    )
    assert summary.status_code == 200
    assert summary.json()["totals_by_currency"][0]["expense_total"] == "80.00"
    assert summary.json()["spending_by_category"][0]["amount"] == "80.00"

    budget = client.post(
        "/api/v1/finance/budgets",
        headers=headers,
        json={
            "category_id": category.json()["id"],
            "period": "2026-11",
            "limit_amount": "100.00",
        },
    )
    assert budget.status_code == 201
    assert budget.json()["spent_amount"] == "80.00"

    listed = client.get("/api/v1/finance/budgets?period=2026-11", headers=headers)
    assert listed.status_code == 200
    assert listed.json()[0]["spent_amount"] == "80.00"


def test_finance_summary_rejects_unknown_timezone(client):
    token = register(client, "timezone-invalid@example.com")
    response = client.get(
        "/api/v1/finance/summary?start_date=2026-11-01&end_date=2026-11-30",
        headers={
            "Authorization": f"Bearer {token}",
            "X-Timezone": "Mars/Olympus",
        },
    )
    assert response.status_code == 422


def test_reversal_is_reported_in_the_period_when_it_occurs(client):
    token = register(client, "historical-reversal@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    today = datetime.now(UTC).date()
    current_month_start = today.replace(day=1)
    previous_month_end = current_month_start - timedelta(days=1)
    previous_month_start = previous_month_end.replace(day=1)
    original_date = previous_month_start.replace(day=15)
    original_occurred_at = datetime.combine(
        original_date, time(12, 0), tzinfo=UTC
    ).isoformat()

    account = client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Conta", "account_type": "checking"},
    )
    category = client.post(
        "/api/v1/finance/categories",
        headers=headers,
        json={"name": "Moradia", "category_type": "expense"},
    )
    original = client.post(
        "/api/v1/finance/transactions",
        headers=headers,
        json={
            "account_id": account.json()["id"],
            "category_id": category.json()["id"],
            "transaction_type": "expense",
            "amount": "250.00",
            "description": "Despesa do mês anterior",
            "occurred_at": original_occurred_at,
            "idempotency_key": "historical-reversal-original-001",
        },
    )
    assert original.status_code == 201
    reversal = client.post(
        f"/api/v1/finance/transactions/{original.json()['id']}/reverse",
        headers=headers,
        params={"idempotency_key": "historical-reversal-credit-001"},
    )
    assert reversal.status_code == 201
    assert reversal.json()["reversal_transaction"]["category_id"] == category.json()["id"]

    previous_historical = client.get(
        "/api/v1/finance/summary"
        f"?start_date={previous_month_start.isoformat()}"
        f"&end_date={previous_month_end.isoformat()}&basis=historical",
        headers=headers,
    )
    current_historical = client.get(
        "/api/v1/finance/summary"
        f"?start_date={current_month_start.isoformat()}"
        f"&end_date={today.isoformat()}&basis=historical",
        headers=headers,
    )
    previous_adjusted = client.get(
        "/api/v1/finance/summary"
        f"?start_date={previous_month_start.isoformat()}"
        f"&end_date={previous_month_end.isoformat()}&basis=adjusted",
        headers=headers,
    )
    current_adjusted = client.get(
        "/api/v1/finance/summary"
        f"?start_date={current_month_start.isoformat()}"
        f"&end_date={today.isoformat()}&basis=adjusted",
        headers=headers,
    )

    assert previous_historical.status_code == 200
    assert previous_historical.json()["totals_by_currency"][0]["expense_total"] == "250.00"
    assert previous_historical.json()["spending_by_category"][0]["amount"] == "250.00"
    assert current_historical.status_code == 200
    assert current_historical.json()["totals_by_currency"][0]["income_total"] == "250.00"
    assert current_historical.json()["spending_by_category"] == []
    assert previous_adjusted.status_code == 200
    assert previous_adjusted.json()["totals_by_currency"] == []
    assert current_adjusted.status_code == 200
    assert current_adjusted.json()["totals_by_currency"] == []


def test_monthly_budget_offsets_a_refunded_expense_in_the_same_period(client):
    token = register(client, "budget-refund@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    today = datetime.now(UTC).date()
    period = today.strftime("%Y-%m")
    occurred_at = datetime.now(UTC).isoformat()
    account = client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Conta", "account_type": "checking"},
    )
    category = client.post(
        "/api/v1/finance/categories",
        headers=headers,
        json={"name": "Mercado", "category_type": "expense"},
    )
    original = client.post(
        "/api/v1/finance/transactions",
        headers=headers,
        json={
            "account_id": account.json()["id"],
            "category_id": category.json()["id"],
            "transaction_type": "expense",
            "amount": "80.00",
            "description": "Compra devolvida",
            "occurred_at": occurred_at,
            "idempotency_key": "budget-refund-original-001",
        },
    )
    assert original.status_code == 201
    reversal = client.post(
        f"/api/v1/finance/transactions/{original.json()['id']}/reverse",
        headers=headers,
        params={"idempotency_key": "budget-refund-credit-001"},
    )
    assert reversal.status_code == 201
    budget = client.post(
        "/api/v1/finance/budgets",
        headers=headers,
        json={
            "category_id": category.json()["id"],
            "period": period,
            "limit_amount": "100.00",
        },
    )
    assert budget.status_code == 201
    assert budget.json()["spent_amount"] == "0.00"




def test_browser_cookie_mutations_require_csrf_on_finance_routes(client):
    csrf = client.get("/api/v1/auth/session/csrf").json()["csrf_token"]
    auth_headers = {"Origin": "http://localhost:5173", "X-CSRF-Token": csrf}
    registered = client.post(
        "/api/v1/auth/session/register",
        headers=auth_headers,
        json={"email": "cookie-finance@example.com", "password": "SenhaTeste123"},
    )
    assert registered.status_code == 201

    payload = {"name": "Conta protegida", "account_type": "checking"}
    rejected = client.post("/api/v1/finance/accounts", json=payload)
    assert rejected.status_code == 403

    accepted = client.post(
        "/api/v1/finance/accounts",
        headers=auth_headers,
        json=payload,
    )
    assert accepted.status_code == 201


def test_csv_transaction_import_is_atomic_and_idempotent(client):
    token = register(client, "csv-import@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    account = client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Conta CSV", "account_type": "checking"},
    )
    account_id = account.json()["id"]
    csv_data = (
        "account_id;transaction_type;amount;description;occurred_at;category_id\n"
        f'{account_id};expense;1.234,56;Compra mercado;2026-11-15T10:00:00-03:00;\n'
    )

    first = client.post(
        "/api/v1/finance/transactions/import-csv",
        headers=headers,
        content=csv_data.encode("utf-8"),
    )
    assert first.status_code == 201
    assert first.json() == {"rows_processed": 1, "created": 1, "skipped": 0}

    second = client.post(
        "/api/v1/finance/transactions/import-csv",
        headers=headers,
        content=csv_data.encode("utf-8"),
    )
    assert second.status_code == 200
    assert second.json() == {"rows_processed": 1, "created": 0, "skipped": 1}

    transactions = client.get("/api/v1/finance/transactions", headers=headers)
    assert transactions.status_code == 200
    assert len(transactions.json()) == 1
    assert transactions.json()[0]["amount"] == "1234.56"


def test_csv_transaction_import_idempotency_survives_reordering_and_normalization(client):
    token = register(client, "csv-reorder@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    account = client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Conta CSV", "account_type": "checking"},
    )
    account_id = account.json()["id"]
    first_csv = (
        "account_id;transaction_type;amount;description;occurred_at\n"
        f'{account_id};expense;1.234,56; Compra A ;2026-11-15T10:00:00-03:00\n'
        f'{account_id};expense;25,00;Compra B;2026-11-16T10:00:00-03:00\n'
    )
    first = client.post(
        "/api/v1/finance/transactions/import-csv",
        headers=headers,
        content=first_csv.encode("utf-8"),
    )
    assert first.status_code == 201
    assert first.json() == {"rows_processed": 2, "created": 2, "skipped": 0}

    reordered_csv = (
        "account_id,transaction_type,amount,description,occurred_at\n"
        f'{account_id},expense,25.00,Compra B,2026-11-16T13:00:00Z\n'
        f'{account_id},expense,1234.56,Compra A,2026-11-15T13:00:00Z\n'
    )
    reordered = client.post(
        "/api/v1/finance/transactions/import-csv",
        headers=headers,
        content=reordered_csv.encode("utf-8"),
    )
    assert reordered.status_code == 200
    assert reordered.json() == {"rows_processed": 2, "created": 0, "skipped": 2}

    duplicated_csv = (
        "account_id,transaction_type,amount,description,occurred_at\n"
        f'{account_id},expense,1234.56,Compra A,2026-11-15T13:00:00Z\n'
        f'{account_id},expense,1234.56,Compra A,2026-11-15T13:00:00Z\n'
    )
    duplicated = client.post(
        "/api/v1/finance/transactions/import-csv",
        headers=headers,
        content=duplicated_csv.encode("utf-8"),
    )
    assert duplicated.status_code == 201
    assert duplicated.json() == {"rows_processed": 2, "created": 1, "skipped": 1}

    transactions = client.get("/api/v1/finance/transactions", headers=headers)
    assert transactions.status_code == 200
    assert len(transactions.json()) == 3


def test_csv_transaction_import_rejects_invalid_row_without_partial_commit(client):
    token = register(client, "csv-atomic@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    account = client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Conta CSV", "account_type": "checking"},
    )
    account_id = account.json()["id"]
    csv_data = (
        "account_id,transaction_type,amount,description,occurred_at\n"
        f"{account_id},expense,10.00,Compra válida,2026-11-15T10:00:00Z\n"
        "00000000-0000-0000-0000-000000000000,expense,20.00,Conta inválida,2026-11-15T11:00:00Z\n"
    )

    imported = client.post(
        "/api/v1/finance/transactions/import-csv",
        headers=headers,
        content=csv_data.encode("utf-8"),
    )
    assert imported.status_code == 404
    assert client.get("/api/v1/finance/transactions", headers=headers).json() == []


def test_csv_transaction_import_rejects_oversized_payload(client):
    token = register(client, "csv-size@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    imported = client.post(
        "/api/v1/finance/transactions/import-csv",
        headers=headers,
        content=b"x" * (1_048_577),
    )
    assert imported.status_code == 413


def test_reversal_across_months_preserves_historical_and_adjusted_period_views(client):
    token = register(client, "reversal-cross-period@example.com")
    headers = {
        "Authorization": f"Bearer {token}",
        "X-Timezone": "America/Sao_Paulo",
    }
    today = datetime.now(UTC).date()
    original_date = today - timedelta(days=65)

    def month_bounds(day):
        start = day.replace(day=1)
        next_month = (start + timedelta(days=32)).replace(day=1)
        return start, next_month - timedelta(days=1)

    original_start, original_end = month_bounds(original_date)
    reversal_start, reversal_end = month_bounds(today)
    assert original_start != reversal_start

    account = client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={
            "name": "Conta de estorno entre períodos",
            "account_type": "checking",
            "opening_balance": "100.00",
        },
    )
    category = client.post(
        "/api/v1/finance/categories",
        headers=headers,
        json={"name": "Compra revertida", "category_type": "expense"},
    )
    original = client.post(
        "/api/v1/finance/transactions",
        headers=headers,
        json={
            "account_id": account.json()["id"],
            "category_id": category.json()["id"],
            "transaction_type": "expense",
            "amount": "42.90",
            "description": "Despesa original",
            "occurred_at": datetime.combine(
                original_date, time(15, 0), tzinfo=UTC
            ).isoformat(),
            "idempotency_key": "reversal-cross-period-original-001",
        },
    )
    assert original.status_code == 201

    reversed_response = client.post(
        f"/api/v1/finance/transactions/{original.json()['id']}/reverse",
        headers=headers,
        params={"idempotency_key": "reversal-cross-period-compensate-001"},
    )
    assert reversed_response.status_code == 201
    assert datetime.fromisoformat(
        reversed_response.json()["reversal_transaction"]["occurred_at"]
    ).date() == today

    def summary(start, end, basis):
        return client.get(
            "/api/v1/finance/summary",
            headers=headers,
            params={
                "start_date": start.isoformat(),
                "end_date": end.isoformat(),
                "basis": basis,
            },
        )

    historical_original = summary(original_start, original_end, "historical")
    adjusted_original = summary(original_start, original_end, "adjusted")
    historical_reversal = summary(reversal_start, reversal_end, "historical")
    adjusted_reversal = summary(reversal_start, reversal_end, "adjusted")

    assert historical_original.status_code == 200
    assert historical_original.json()["totals_by_currency"] == [
        {
            "currency": "BRL",
            "income_total": "0.00",
            "expense_total": "42.90",
            "net_flow": "-42.90",
        }
    ]
    assert len(historical_original.json()["spending_by_category"]) == 1
    assert historical_original.json()["spending_by_category"][0]["amount"] == "42.90"
    assert adjusted_original.status_code == 200
    assert adjusted_original.json()["totals_by_currency"] == []
    assert adjusted_original.json()["spending_by_category"] == []

    assert historical_reversal.status_code == 200
    assert historical_reversal.json()["totals_by_currency"] == [
        {
            "currency": "BRL",
            "income_total": "42.90",
            "expense_total": "0.00",
            "net_flow": "42.90",
        }
    ]
    assert adjusted_reversal.status_code == 200
    assert adjusted_reversal.json()["totals_by_currency"] == []

    balance = client.get(
        f"/api/v1/finance/accounts/{account.json()['id']}/balance",
        headers=headers,
    )
    assert balance.status_code == 200
    assert balance.json()["balance"] == "100.00"


def test_monthly_budget_isolates_currency_and_keeps_exact_over_limit_values(client):
    token = register(client, "budget-currency-overlimit@example.com")
    headers = {
        "Authorization": f"Bearer {token}",
        "X-Timezone": "America/Sao_Paulo",
    }
    category = client.post(
        "/api/v1/finance/categories",
        headers=headers,
        json={"name": "Despesas internacionais", "category_type": "expense"},
    )
    brl_account = client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Conta BRL", "account_type": "checking", "currency": "BRL"},
    )
    usd_account = client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Conta USD", "account_type": "checking", "currency": "USD"},
    )
    assert category.status_code == brl_account.status_code == usd_account.status_code == 201

    for account, amount, key in (
        (brl_account, "90.00", "budget-currency-brl-001"),
        (usd_account, "50.00", "budget-currency-usd-001"),
    ):
        transaction = client.post(
            "/api/v1/finance/transactions",
            headers=headers,
            json={
                "account_id": account.json()["id"],
                "category_id": category.json()["id"],
                "transaction_type": "expense",
                "amount": amount,
                "description": "Despesa de teste por moeda",
                "occurred_at": "2026-11-15T15:00:00+00:00",
                "idempotency_key": key,
            },
        )
        assert transaction.status_code == 201

    budget = client.post(
        "/api/v1/finance/budgets",
        headers=headers,
        json={
            "category_id": category.json()["id"],
            "period": "2026-11",
            "currency": "USD",
            "limit_amount": "40.00",
        },
    )
    assert budget.status_code == 201
    assert budget.json()["currency"] == "USD"
    assert budget.json()["spent_amount"] == "50.00"
    assert budget.json()["remaining_amount"] == "-10.00"
    assert budget.json()["usage_percent"] == "125.00"
    assert budget.json()["status"] == "over_limit"

    brl_budget = client.post(
        "/api/v1/finance/budgets",
        headers=headers,
        json={
            "category_id": category.json()["id"],
            "period": "2026-11",
            "currency": "BRL",
            "limit_amount": "100.00",
        },
    )
    assert brl_budget.status_code == 201
    assert brl_budget.json()["spent_amount"] == "90.00"
    assert brl_budget.json()["remaining_amount"] == "10.00"
    assert brl_budget.json()["usage_percent"] == "90.00"
    assert brl_budget.json()["status"] == "within_limit"


@settings(
    max_examples=8,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(cents=st.integers(min_value=1, max_value=50_000), nonce=st.uuids())
def test_property_transaction_reversal_preserves_account_balance(client, cents, nonce):
    token = register(client, f"finance-property-{nonce.hex}@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    account = client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={
            "name": "Conta property-based",
            "account_type": "checking",
            "opening_balance": "500.00",
        },
    )
    assert account.status_code == 201
    amount = f"{cents // 100}.{cents % 100:02d}"
    transaction = client.post(
        "/api/v1/finance/transactions",
        headers=headers,
        json={
            "account_id": account.json()["id"],
            "transaction_type": "expense",
            "amount": amount,
            "description": "Despesa gerada por propriedade",
            "occurred_at": datetime.now(UTC).isoformat(),
            "idempotency_key": f"property-expense-{nonce.hex}",
        },
    )
    assert transaction.status_code == 201
    reversal = client.post(
        f"/api/v1/finance/transactions/{transaction.json()['id']}/reverse",
        headers=headers,
        params={"idempotency_key": f"property-reversal-{nonce.hex}"},
    )
    assert reversal.status_code == 201
    balance = client.get(
        f"/api/v1/finance/accounts/{account.json()['id']}/balance",
        headers=headers,
    )
    assert balance.status_code == 200
    assert balance.json()["balance"] == "500.00"
