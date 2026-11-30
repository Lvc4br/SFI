# ruff: noqa: E501
from datetime import UTC, date, datetime
from fastapi.testclient import TestClient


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
        json={"name": "Conta", "account_type": "checking"},
    )
    assert response.status_code == 201
    return response.json()["id"]


def create_transaction(client: TestClient, headers: dict[str, str], account_id: str, kind: str, amount: str, key: str) -> str:
    response = client.post(
        "/api/v1/finance/transactions",
        headers=headers,
        json={
            "account_id": account_id,
            "transaction_type": kind,
            "amount": amount,
            "description": f"Teste {kind}",
            "occurred_at": datetime.now(UTC).isoformat(),
            "idempotency_key": key,
        },
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_statement_import_suggests_matches_and_completes(client: TestClient) -> None:
    headers = register(client, "reconciliation@example.com")
    account_id = create_account(client, headers)
    income_id = create_transaction(client, headers, account_id, "income", "100.00", "recon-income-0001")
    expense_id = create_transaction(client, headers, account_id, "expense", "20.00", "recon-expense-0001")
    today = date.today()
    csv_body = (
        "date;description;amount;type;reference\n"
        f"{today:%d/%m/%Y};Crédito recebido;100,00;income;EXT-001\n"
        f"{today:%d/%m/%Y};Compra;20,00;expense;EXT-002\n"
    )
    url = (
        f"/api/v1/finance/accounts/{account_id}/reconciliations/import-csv"
        f"?period_start={today.isoformat()}&period_end={today.isoformat()}"
        "&opening_balance=1000.00&closing_balance=1080.00"
    )
    imported = client.post(url, headers=headers, content=csv_body)
    assert imported.status_code == 201
    assert len(imported.json()["items"]) == 2
    by_reference = {item["external_reference"]: item for item in imported.json()["items"]}
    assert by_reference["EXT-001"]["suggested_transaction_id"] == income_id
    assert by_reference["EXT-002"]["suggested_transaction_id"] == expense_id

    for reference, transaction_id in (("EXT-001", income_id), ("EXT-002", expense_id)):
        item_id = by_reference[reference]["id"]
        matched = client.post(
            f"/api/v1/finance/reconciliations/{imported.json()['id']}/items/{item_id}/match",
            headers=headers,
            json={"transaction_id": transaction_id},
        )
        assert matched.status_code == 200
        assert matched.json()["status"] == "matched"

    completed = client.post(
        f"/api/v1/finance/reconciliations/{imported.json()['id']}/complete",
        headers=headers,
    )
    assert completed.status_code == 200
    assert completed.json()["unmatched_items"] == 0
    assert completed.json()["unmatched_book_transactions"] == 0
    assert completed.json()["statement_difference"] == "0.00"

    retry = client.post(url, headers=headers, content=csv_body)
    assert retry.status_code == 200
    assert retry.json()["id"] == imported.json()["id"]


def test_reconciliation_rejects_unmatched_or_wrong_transaction(client: TestClient) -> None:
    headers = register(client, "reconciliation-mismatch@example.com")
    account_id = create_account(client, headers)
    transaction_id = create_transaction(client, headers, account_id, "expense", "15.00", "recon-mismatch-0001")
    today = date.today()
    csv_body = f"date,description,amount,type\n{today.isoformat()},Compra,25.00,expense\n"
    url = (
        f"/api/v1/finance/accounts/{account_id}/reconciliations/import-csv"
        f"?period_start={today.isoformat()}&period_end={today.isoformat()}"
        "&opening_balance=100.00&closing_balance=75.00"
    )
    imported = client.post(url, headers=headers, content=csv_body)
    assert imported.status_code == 201
    item_id = imported.json()["items"][0]["id"]
    wrong_match = client.post(
        f"/api/v1/finance/reconciliations/{imported.json()['id']}/items/{item_id}/match",
        headers=headers,
        json={"transaction_id": transaction_id},
    )
    assert wrong_match.status_code == 422
    incomplete = client.post(
        f"/api/v1/finance/reconciliations/{imported.json()['id']}/complete",
        headers=headers,
    )
    assert incomplete.status_code == 409


def test_advanced_reports_aggregate_by_month_and_category(client: TestClient) -> None:
    headers = register(client, "reports@example.com")
    account_id = create_account(client, headers)
    category = client.post(
        "/api/v1/finance/categories",
        headers=headers,
        json={"name": "Moradia", "category_type": "expense"},
    )
    assert category.status_code == 201
    period = date.today().strftime("%Y-%m")
    budget = client.post(
        "/api/v1/finance/budgets",
        headers=headers,
        json={"category_id": category.json()["id"], "period": period, "currency": "BRL", "limit_amount": "1500.00"},
    )
    assert budget.status_code == 201
    today = datetime.now(UTC).isoformat()
    client.post(
        "/api/v1/finance/transactions",
        headers=headers,
        json={
            "account_id": account_id,
            "transaction_type": "income",
            "amount": "3000.00",
            "description": "Salário",
            "occurred_at": today,
            "idempotency_key": "report-income-0001",
        },
    )
    client.post(
        "/api/v1/finance/transactions",
        headers=headers,
        json={
            "account_id": account_id,
            "category_id": category.json()["id"],
            "transaction_type": "expense",
            "amount": "1200.00",
            "description": "Aluguel",
            "occurred_at": today,
            "idempotency_key": "report-expense-0001",
        },
    )
    start = date.today().replace(day=1).isoformat()
    end = date.today().isoformat()
    cash_flow = client.get(
        f"/api/v1/reports/cash-flow?start_date={start}&end_date={end}",
        headers=headers,
    )
    assert cash_flow.status_code == 200
    assert cash_flow.json()["periods"][0]["income"] == "3000.00"
    assert cash_flow.json()["periods"][0]["expense"] == "1200.00"

    breakdown = client.get(
        f"/api/v1/reports/expense-breakdown?start_date={start}&end_date={end}",
        headers=headers,
    )
    assert breakdown.status_code == 200
    assert breakdown.json()["totals"][0]["category_name"] == "Moradia"
    assert breakdown.json()["totals"][0]["total"] == "1200.00"
    performance = client.get(f"/api/v1/reports/budget-performance?period={period}", headers=headers)
    assert performance.status_code == 200
    assert performance.json()["items"][0]["spent"] == "1200.00"
    assert performance.json()["items"][0]["remaining"] == "300.00"
