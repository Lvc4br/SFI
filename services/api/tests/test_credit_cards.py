from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace

from fastapi.testclient import TestClient

from sfi_api.routers.credit_cards import _invoice_status


def _register(test_client: TestClient, email: str) -> dict[str, str]:
    response = test_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "SenhaTeste123"},
    )
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _create_card(test_client: TestClient, headers: dict[str, str]):
    account = test_client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Cartão principal", "account_type": "credit"},
    )
    assert account.status_code == 201
    card = test_client.post(
        "/api/v1/credit-cards",
        headers=headers,
        json={
            "account_id": account.json()["id"],
            "name": "Cartão principal",
            "credit_limit": "5000.00",
            "closing_day": 25,
            "due_day": 5,
            "timezone": "America/Sao_Paulo",
        },
    )
    assert card.status_code == 201
    return account.json(), card.json()


def test_credit_card_purchase_splits_exact_cents_and_creates_invoices(test_client):
    headers = _register(test_client, "credit-card-owner@example.com")
    _, card = _create_card(test_client, headers)
    category = test_client.post(
        "/api/v1/finance/categories",
        headers=headers,
        json={"name": "Eletrônicos", "category_type": "expense"},
    )
    assert category.status_code == 201

    purchase = test_client.post(
        f"/api/v1/credit-cards/{card['id']}/purchases",
        headers=headers,
        json={
            "category_id": category.json()["id"],
            "description": "Notebook",
            "amount": "100.00",
            "installments_count": 3,
            "purchased_at": "2026-11-26T12:00:00-03:00",
            "idempotency_key": "card-purchase-idem-0001",
        },
    )
    assert purchase.status_code == 201
    assert purchase.json()["amount"] == "100.00"
    retry_purchase = test_client.post(
        f"/api/v1/credit-cards/{card['id']}/purchases",
        headers=headers,
        json={
            "category_id": category.json()["id"],
            "description": "Notebook",
            "amount": "100.00",
            "installments_count": 3,
            "purchased_at": "2026-11-26T12:00:00-03:00",
            "idempotency_key": "card-purchase-idem-0001",
        },
    )
    assert retry_purchase.status_code == 200
    assert retry_purchase.json()["id"] == purchase.json()["id"]

    invoices = test_client.get(
        f"/api/v1/credit-cards/{card['id']}/invoices",
        headers=headers,
    )
    assert invoices.status_code == 200
    assert len(invoices.json()) == 3
    assert [invoice["total_amount"] for invoice in invoices.json()] == [
        "33.33", "33.33", "33.34"
    ] or sorted(invoice["total_amount"] for invoice in invoices.json()) == [
        "33.33", "33.33", "33.34"
    ]
    assert sum(float(invoice["total_amount"]) for invoice in invoices.json()) == 100.0
    first_invoice = invoices.json()[0]
    lines = test_client.get(
        f"/api/v1/credit-cards/{card['id']}/invoices/{first_invoice['id']}/installments",
        headers=headers,
    )
    assert lines.status_code == 200
    assert len(lines.json()) == 1
    assert lines.json()[0]["description"] == "Notebook"


def test_invoice_partial_payment_is_a_transfer_not_a_second_expense(test_client):
    headers = _register(test_client, "credit-card-payment@example.com")
    _, card = _create_card(test_client, headers)
    bank = test_client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Conta corrente", "account_type": "checking", "opening_balance": "1000.00"},
    )
    assert bank.status_code == 201

    purchase = test_client.post(
        f"/api/v1/credit-cards/{card['id']}/purchases",
        headers=headers,
        json={
            "description": "Compra à vista",
            "amount": "120.00",
            "installments_count": 1,
            "purchased_at": datetime.now(UTC).isoformat(),
            "idempotency_key": "card-payment-purchase-001",
        },
    )
    assert purchase.status_code == 201
    invoices = test_client.get(f"/api/v1/credit-cards/{card['id']}/invoices", headers=headers)
    invoice = invoices.json()[0]

    payment = test_client.post(
        f"/api/v1/credit-cards/{card['id']}/invoices/{invoice['id']}/payments",
        headers=headers,
        json={
            "source_account_id": bank.json()["id"],
            "amount": "40.00",
            "paid_at": datetime.now(UTC).isoformat(),
            "idempotency_key": "card-invoice-payment-001",
        },
    )
    assert payment.status_code == 201
    assert payment.json()["outstanding_amount"] == "80.00"
    assert payment.json()["status"] == "partially_paid"
    overpayment = test_client.post(
        f"/api/v1/credit-cards/{card['id']}/invoices/{invoice['id']}/payments",
        headers=headers,
        json={
            "source_account_id": bank.json()["id"],
            "amount": "100.00",
            "paid_at": datetime.now(UTC).isoformat(),
            "idempotency_key": "card-invoice-overpayment-001",
        },
    )
    assert overpayment.status_code == 422

    transactions = test_client.get("/api/v1/finance/transactions", headers=headers)
    assert transactions.status_code == 200
    purchase_expenses = [
        item for item in transactions.json()
        if item["description"] == "Compra à vista" and item["transfer_id"] is None
    ]
    assert len(purchase_expenses) == 1
    retry = test_client.post(
        f"/api/v1/credit-cards/{card['id']}/invoices/{invoice['id']}/payments",
        headers=headers,
        json={
            "source_account_id": bank.json()["id"],
            "amount": "40.00",
            "paid_at": payment.json()["paid_at"],
            "idempotency_key": "card-invoice-payment-001",
        },
    )
    assert retry.status_code == 200
    conflicting_retry = test_client.post(
        f"/api/v1/credit-cards/{card['id']}/invoices/{invoice['id']}/payments",
        headers=headers,
        json={
            "source_account_id": bank.json()["id"],
            "amount": "40.00",
            "paid_at": "2026-11-28T12:00:00-03:00",
            "idempotency_key": "card-invoice-payment-001",
        },
    )
    assert conflicting_retry.status_code == 409

    reversed_payment = test_client.post(
        f"/api/v1/finance/transfers/{payment.json()['transfer_id']}/reverse",
        headers=headers,
        params={"idempotency_key": "card-payment-reversal-001"},
    )
    assert reversed_payment.status_code == 201
    refreshed_invoices = test_client.get(
        f"/api/v1/credit-cards/{card['id']}/invoices",
        headers=headers,
    )
    refreshed_invoice = next(item for item in refreshed_invoices.json() if item["id"] == invoice["id"])
    assert refreshed_invoice["paid_amount"] == "0.00"
    assert refreshed_invoice["outstanding_amount"] == "120.00"


def test_credit_card_and_invoice_data_are_isolated_between_users(test_client):
    owner_headers = _register(test_client, "credit-card-private@example.com")
    other_headers = _register(test_client, "credit-card-other@example.com")
    _, card = _create_card(test_client, owner_headers)

    assert test_client.get("/api/v1/credit-cards", headers=other_headers).json() == []
    foreign_purchase = test_client.post(
        f"/api/v1/credit-cards/{card['id']}/purchases",
        headers=other_headers,
        json={
            "description": "Acesso indevido",
            "amount": "10.00",
            "installments_count": 1,
            "idempotency_key": "foreign-card-purchase-0001",
        },
    )
    assert foreign_purchase.status_code == 404


def test_credit_card_rejects_non_credit_account_and_income_category(test_client):
    headers = _register(test_client, "credit-card-validation@example.com")
    cash = test_client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Dinheiro", "account_type": "cash"},
    )
    invalid_card = test_client.post(
        "/api/v1/credit-cards",
        headers=headers,
        json={
            "account_id": cash.json()["id"],
            "name": "Não é cartão",
            "credit_limit": "1000.00",
            "closing_day": 25,
            "due_day": 5,
        },
    )
    assert invalid_card.status_code == 422

    _, card = _create_card(test_client, headers)
    income = test_client.post(
        "/api/v1/finance/categories",
        headers=headers,
        json={"name": "Salário", "category_type": "income"},
    )
    invalid_purchase = test_client.post(
        f"/api/v1/credit-cards/{card['id']}/purchases",
        headers=headers,
        json={
            "category_id": income.json()["id"],
            "description": "Compra inválida",
            "amount": "20.00",
            "idempotency_key": "invalid-card-purchase-001",
        },
    )
    assert invalid_purchase.status_code == 422


def test_credit_card_rejects_purchase_above_available_limit(test_client):
    headers = _register(test_client, "credit-card-limit@example.com")
    _, card = _create_card(test_client, headers)
    rejected = test_client.post(
        f"/api/v1/credit-cards/{card['id']}/purchases",
        headers=headers,
        json={
            "description": "Compra acima do limite",
            "amount": "5000.01",
            "installments_count": 1,
            "idempotency_key": "card-over-limit-purchase-001",
        },
    )
    assert rejected.status_code == 422
    assert "limite disponível" in rejected.json()["detail"]


def test_card_purchase_cannot_use_generic_transaction_reversal(test_client):
    headers = _register(test_client, "credit-card-reversal-guard@example.com")
    _, card = _create_card(test_client, headers)
    purchase = test_client.post(
        f"/api/v1/credit-cards/{card['id']}/purchases",
        headers=headers,
        json={
            "description": "Compra protegida",
            "amount": "75.00",
            "installments_count": 1,
            "idempotency_key": "card-reversal-guard-001",
        },
    )
    assert purchase.status_code == 201
    transactions = test_client.get("/api/v1/finance/transactions", headers=headers)
    purchase_transaction = next(
        item for item in transactions.json()
        if item["description"] == "Compra protegida"
    )
    reversal = test_client.post(
        f"/api/v1/finance/transactions/{purchase_transaction['id']}/reverse",
        headers=headers,
        params={"idempotency_key": "card-reversal-guard-reverse-001"},
    )
    assert reversal.status_code == 409


def test_credit_card_available_limit_includes_opening_balance(test_client):
    headers = _register(test_client, "credit-card-opening-balance@example.com")
    account = test_client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={
            "name": "Cartão com saldo anterior",
            "account_type": "credit",
            "opening_balance": "4900.00",
        },
    )
    assert account.status_code == 201
    card = test_client.post(
        "/api/v1/credit-cards",
        headers=headers,
        json={
            "account_id": account.json()["id"],
            "name": "Cartão com saldo anterior",
            "credit_limit": "5000.00",
            "closing_day": 25,
            "due_day": 5,
        },
    )
    assert card.status_code == 201
    rejected = test_client.post(
        f"/api/v1/credit-cards/{card.json()['id']}/purchases",
        headers=headers,
        json={
            "description": "Compra que excede limite disponível",
            "amount": "101.00",
            "installments_count": 1,
            "idempotency_key": "card-opening-balance-limit-001",
        },
    )
    assert rejected.status_code == 422


def test_card_purchase_reversal_creates_credit_without_reversing_bank_payment(test_client):
    headers = _register(test_client, "card-purchase-reversal@example.com")
    credit_account, card = _create_card(test_client, headers)
    bank = test_client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Conta corrente", "account_type": "checking", "opening_balance": "1000.00"},
    )
    assert bank.status_code == 201
    purchase = test_client.post(
        f"/api/v1/credit-cards/{card['id']}/purchases",
        headers=headers,
        json={
            "description": "Compra a devolver",
            "amount": "120.00",
            "installments_count": 1,
            "purchased_at": "2026-11-20T12:00:00-03:00",
            "idempotency_key": "card-reversal-purchase-0001",
        },
    )
    assert purchase.status_code == 201
    invoice = test_client.get(
        f"/api/v1/credit-cards/{card['id']}/invoices", headers=headers,
    ).json()[0]
    payment = test_client.post(
        f"/api/v1/credit-cards/{card['id']}/invoices/{invoice['id']}/payments",
        headers=headers,
        json={
            "source_account_id": bank.json()["id"],
            "amount": "40.00",
            "paid_at": "2026-11-25T12:00:00-03:00",
            "idempotency_key": "card-reversal-payment-0001",
        },
    )
    assert payment.status_code == 201

    reversal = test_client.post(
        f"/api/v1/credit-cards/{card['id']}/purchases/{purchase.json()['id']}/reverse",
        headers=headers,
        params={"idempotency_key": "card-reversal-request-0001"},
        json={
            "reason": "Estabelecimento cancelou a compra",
            "reversed_at": "2026-12-15T16:00:00+00:00",
        },
    )
    assert reversal.status_code == 201
    assert reversal.json()["amount"] == "120.00"
    assert len(reversal.json()["allocations"]) == 1

    invoices = test_client.get(
        f"/api/v1/credit-cards/{card['id']}/invoices", headers=headers,
    )
    updated = next(item for item in invoices.json() if item["id"] == invoice["id"])
    assert updated["total_amount"] == "0.00"
    assert updated["paid_amount"] == "40.00"
    assert updated["outstanding_amount"] == "0.00"
    assert updated["credit_amount"] == "40.00"
    assert updated["status"] == "credited"
    invoice_lines = test_client.get(
        f"/api/v1/credit-cards/{card['id']}/invoices/{invoice['id']}/installments",
        headers=headers,
    )
    assert invoice_lines.status_code == 200
    assert invoice_lines.json()[0]["amount"] == "120.00"
    assert invoice_lines.json()[0]["reversed_amount"] == "120.00"
    assert invoice_lines.json()[0]["net_amount"] == "0.00"

    transactions = test_client.get("/api/v1/finance/transactions", headers=headers)
    assert transactions.status_code == 200
    original_entry = next(item for item in transactions.json() if item["description"] == "Compra a devolver")
    reversal_entry = next(item for item in transactions.json() if "Estorno de compra no cartão" in item["description"])
    assert reversal_entry["reversal_of_transaction_id"] == original_entry["id"]
    bank_balance = test_client.get(
        f"/api/v1/finance/accounts/{bank.json()['id']}/balance", headers=headers,
    )
    card_balance = test_client.get(
        f"/api/v1/finance/accounts/{credit_account['id']}/balance", headers=headers,
    )
    assert bank_balance.status_code == card_balance.status_code == 200
    assert bank_balance.json()["balance"] == "960.00"
    # Credit-card account balances use the liability convention: a credit reduces the amount owed, so it is negative.
    assert card_balance.json()["balance"] == "-40.00"

    net_worth = test_client.get("/api/v1/wealth/net-worth", headers=headers)
    assert net_worth.status_code == 200
    brl = net_worth.json()["totals_by_currency"][0]
    # The R$40 credit balance offsets the R$40 cash payment; the reversed purchase
    # must not leave a residual card liability or change the user's net worth.
    assert brl["assets"] == "1000.00"
    assert brl["liabilities"] == "0.00"
    assert brl["net_worth"] == "1000.00"

    retry = test_client.post(
        f"/api/v1/credit-cards/{card['id']}/purchases/{purchase.json()['id']}/reverse",
        headers=headers,
        params={"idempotency_key": "card-reversal-request-0001"},
        json={
            "reason": "Estabelecimento cancelou a compra",
            "reversed_at": "2026-12-15T13:00:00-03:00",
        },
    )
    assert retry.status_code == 200
    assert retry.json()["id"] == reversal.json()["id"]

    conflict = test_client.post(
        f"/api/v1/credit-cards/{card['id']}/purchases/{purchase.json()['id']}/reverse",
        headers=headers,
        params={"idempotency_key": "card-reversal-request-0002"},
        json={"reason": "Outro pedido"},
    )
    assert conflict.status_code == 409


def test_card_purchase_reversal_isolated_between_users(test_client):
    owner = _register(test_client, "card-reversal-owner@example.com")
    other = _register(test_client, "card-reversal-other@example.com")
    _, card = _create_card(test_client, owner)
    purchase = test_client.post(
        f"/api/v1/credit-cards/{card['id']}/purchases",
        headers=owner,
        json={
            "description": "Compra privada",
            "amount": "30.00",
            "installments_count": 1,
            "idempotency_key": "card-reversal-private-001",
        },
    )
    assert purchase.status_code == 201
    denied = test_client.post(
        f"/api/v1/credit-cards/{card['id']}/purchases/{purchase.json()['id']}/reverse",
        headers=other,
        params={"idempotency_key": "card-reversal-foreign-001"},
        json={"reason": "Tentativa externa"},
    )
    assert denied.status_code == 404



def test_card_purchase_reversal_of_open_unpaid_invoice_closes_obligation(test_client):
    headers = _register(test_client, "card-reversal-open@example.com")
    _, card = _create_card(test_client, headers)
    bank = test_client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Conta de pagamento", "account_type": "checking", "opening_balance": "100.00"},
    )
    assert bank.status_code == 201
    purchase = test_client.post(
        f"/api/v1/credit-cards/{card['id']}/purchases",
        headers=headers,
        json={
            "description": "Compra em fatura aberta",
            "amount": "85.00",
            "installments_count": 1,
            "purchased_at": "2026-12-15T12:00:00-03:00",
            "idempotency_key": "card-reversal-open-purchase-001",
        },
    )
    assert purchase.status_code == 201

    invoices = test_client.get(
        f"/api/v1/credit-cards/{card['id']}/invoices", headers=headers,
    )
    invoice = invoices.json()[0]
    assert invoice["status"] == "open"
    assert invoice["outstanding_amount"] == "85.00"

    reversal = test_client.post(
        f"/api/v1/credit-cards/{card['id']}/purchases/{purchase.json()['id']}/reverse",
        headers=headers,
        params={"idempotency_key": "card-reversal-open-request-001"},
        json={"reason": "Cancelamento antes do fechamento"},
    )
    assert reversal.status_code == 201
    refreshed = test_client.get(
        f"/api/v1/credit-cards/{card['id']}/invoices", headers=headers,
    )
    updated = next(item for item in refreshed.json() if item["id"] == invoice["id"])
    assert updated["total_amount"] == "0.00"
    assert updated["paid_amount"] == "0.00"
    assert updated["outstanding_amount"] == "0.00"
    assert updated["credit_amount"] == "0.00"
    assert updated["status"] == "credited"
    payment_after_credit = test_client.post(
        f"/api/v1/credit-cards/{card['id']}/invoices/{invoice['id']}/payments",
        headers=headers,
        json={
            "source_account_id": bank.json()["id"],
            "amount": "1.00",
            "paid_at": datetime.now(UTC).isoformat(),
            "idempotency_key": "card-credited-payment-001",
        },
    )
    assert payment_after_credit.status_code == 409
    assert payment_after_credit.json()["detail"] == "A fatura não possui saldo pendente para pagamento."


def test_card_purchase_reversal_of_fully_paid_invoice_preserves_payment_and_creates_credit(test_client):
    headers = _register(test_client, "card-reversal-paid@example.com")
    credit_account, card = _create_card(test_client, headers)
    bank = test_client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Conta corrente", "account_type": "checking", "opening_balance": "500.00"},
    )
    assert bank.status_code == 201
    purchase = test_client.post(
        f"/api/v1/credit-cards/{card['id']}/purchases",
        headers=headers,
        json={
            "description": "Compra já quitada",
            "amount": "95.00",
            "installments_count": 1,
            "purchased_at": "2026-11-20T12:00:00-03:00",
            "idempotency_key": "card-reversal-paid-purchase-001",
        },
    )
    assert purchase.status_code == 201
    invoice = test_client.get(
        f"/api/v1/credit-cards/{card['id']}/invoices", headers=headers,
    ).json()[0]
    payment = test_client.post(
        f"/api/v1/credit-cards/{card['id']}/invoices/{invoice['id']}/payments",
        headers=headers,
        json={
            "source_account_id": bank.json()["id"],
            "amount": "95.00",
            "paid_at": "2026-11-25T12:00:00-03:00",
            "idempotency_key": "card-reversal-paid-payment-001",
        },
    )
    assert payment.status_code == 201

    reversal = test_client.post(
        f"/api/v1/credit-cards/{card['id']}/purchases/{purchase.json()['id']}/reverse",
        headers=headers,
        params={"idempotency_key": "card-reversal-paid-request-001"},
        json={"reason": "Estabelecimento devolveu o valor"},
    )
    assert reversal.status_code == 201
    updated = next(
        item for item in test_client.get(
            f"/api/v1/credit-cards/{card['id']}/invoices", headers=headers,
        ).json()
        if item["id"] == invoice["id"]
    )
    assert updated["total_amount"] == "0.00"
    assert updated["paid_amount"] == "95.00"
    assert updated["outstanding_amount"] == "0.00"
    assert updated["credit_amount"] == "95.00"
    assert updated["status"] == "credited"

    bank_balance = test_client.get(
        f"/api/v1/finance/accounts/{bank.json()['id']}/balance", headers=headers,
    )
    card_balance = test_client.get(
        f"/api/v1/finance/accounts/{credit_account['id']}/balance", headers=headers,
    )
    assert bank_balance.status_code == card_balance.status_code == 200
    assert bank_balance.json()["balance"] == "405.00"
    assert card_balance.json()["balance"] == "-95.00"


def test_card_purchase_reversal_allocates_each_installment_to_its_original_invoice(test_client):
    headers = _register(test_client, "card-reversal-installments@example.com")
    _, card = _create_card(test_client, headers)
    purchase = test_client.post(
        f"/api/v1/credit-cards/{card['id']}/purchases",
        headers=headers,
        json={
            "description": "Compra parcelada em três ciclos",
            "amount": "100.00",
            "installments_count": 3,
            "purchased_at": "2026-11-20T12:00:00-03:00",
            "idempotency_key": "card-reversal-installments-purchase-001",
        },
    )
    assert purchase.status_code == 201

    reversal = test_client.post(
        f"/api/v1/credit-cards/{card['id']}/purchases/{purchase.json()['id']}/reverse",
        headers=headers,
        params={"idempotency_key": "card-reversal-installments-request-001"},
        json={"reason": "Cancelamento da compra parcelada"},
    )
    assert reversal.status_code == 201
    allocations = reversal.json()["allocations"]
    assert len(allocations) == 3
    assert sum(Decimal(item["amount"]) for item in allocations) == Decimal("100.00")
    assert len({item["invoice_id"] for item in allocations}) == 3

    invoices = test_client.get(
        f"/api/v1/credit-cards/{card['id']}/invoices", headers=headers,
    )
    assert invoices.status_code == 200
    original_invoices = [
        item for item in invoices.json()
        if item["id"] in {allocation["invoice_id"] for allocation in allocations}
    ]
    assert len(original_invoices) == 3
    assert all(item["total_amount"] == "0.00" for item in original_invoices)
    assert all(item["outstanding_amount"] == "0.00" for item in original_invoices)



def _status_for_test(*, total, paid, reversal, due_date, now, timezone="America/Sao_Paulo", closed_at=None):
    total_amount = Decimal(total)
    paid_amount = Decimal(paid)
    reversal_amount = Decimal(reversal)
    outstanding = max(total_amount - paid_amount, Decimal("0.00"))
    credit_amount = max(paid_amount - total_amount, Decimal("0.00"))
    invoice = SimpleNamespace(
        due_date=due_date,
        period_end=datetime(2027, 1, 1, tzinfo=UTC),
        closed_at=closed_at,
    )
    card = SimpleNamespace(timezone=timezone)
    return _invoice_status(
        total_amount, paid_amount, outstanding, credit_amount,
        reversal_amount, invoice, card, now,
    )


def test_invoice_status_distinguishes_reversal_credit_from_payment():
    due = datetime(2027, 1, 5, 3, tzinfo=UTC)
    now = datetime(2026, 12, 20, 12, tzinfo=UTC)
    assert _status_for_test(
        total="0.00", paid="0.00", reversal="85.00", due_date=due, now=now,
    ) == "credited"
    assert _status_for_test(
        total="50.00", paid="50.00", reversal="100.00", due_date=due, now=now,
    ) == "paid"
    assert _status_for_test(
        total="50.00", paid="70.00", reversal="100.00", due_date=due, now=now,
    ) == "credited"
    assert _status_for_test(
        total="50.00", paid="0.00", reversal="100.00", due_date=due, now=now,
    ) == "open"
    assert _status_for_test(
        total="50.00", paid="20.00", reversal="100.00", due_date=due, now=now,
    ) == "partially_paid"


def test_invoice_status_uses_card_local_due_date_not_midnight_utc():
    due_sp = datetime(2026, 12, 6, 3, tzinfo=UTC)
    assert _status_for_test(
        total="50.00", paid="0.00", reversal="0.00", due_date=due_sp,
        now=datetime(2026, 12, 6, 3, tzinfo=UTC),
    ) == "open"
    assert _status_for_test(
        total="50.00", paid="0.00", reversal="0.00", due_date=due_sp,
        now=datetime(2026, 12, 7, 2, 59, 59, tzinfo=UTC),
    ) == "open"
    assert _status_for_test(
        total="50.00", paid="0.00", reversal="0.00", due_date=due_sp,
        now=datetime(2026, 12, 7, 3, tzinfo=UTC),
    ) == "overdue"
    assert _status_for_test(
        total="50.00", paid="20.00", reversal="0.00", due_date=due_sp,
        now=datetime(2026, 12, 7, 3, tzinfo=UTC),
    ) == "overdue"


def test_invoice_status_respects_non_sao_paulo_card_timezone():
    due_ny = datetime(2026, 12, 6, 5, tzinfo=UTC)
    assert _status_for_test(
        total="50.00", paid="0.00", reversal="0.00", due_date=due_ny,
        now=datetime(2026, 12, 7, 4, 59, 59, tzinfo=UTC),
        timezone="America/New_York",
    ) == "open"
    assert _status_for_test(
        total="50.00", paid="0.00", reversal="0.00", due_date=due_ny,
        now=datetime(2026, 12, 7, 5, tzinfo=UTC),
        timezone="America/New_York",
    ) == "overdue"
    assert _status_for_test(
        total="0.00", paid="0.00", reversal="100.00", due_date=due_ny,
        now=datetime(2026, 12, 8, 5, tzinfo=UTC),
        timezone="America/New_York",
    ) == "credited"



def test_card_purchase_reversal_is_excluded_from_category_budget(test_client):
    headers = _register(test_client, "card-reversal-budget@example.com")
    _, card = _create_card(test_client, headers)
    category = test_client.post(
        "/api/v1/finance/categories",
        headers=headers,
        json={"name": "Compras online", "category_type": "expense"},
    )
    assert category.status_code == 201

    purchase = test_client.post(
        f"/api/v1/credit-cards/{card['id']}/purchases",
        headers=headers,
        json={
            "category_id": category.json()["id"],
            "description": "Compra para orçamento",
            "amount": "80.00",
            "installments_count": 1,
            "purchased_at": "2026-11-20T12:00:00-03:00",
            "idempotency_key": "card-reversal-budget-purchase-001",
        },
    )
    assert purchase.status_code == 201

    reversal = test_client.post(
        f"/api/v1/credit-cards/{card['id']}/purchases/{purchase.json()['id']}/reverse",
        headers=headers,
        params={"idempotency_key": "card-reversal-budget-request-001"},
        json={"reason": "Compra devolvida"},
    )
    assert reversal.status_code == 201

    budget = test_client.post(
        "/api/v1/finance/budgets",
        headers=headers,
        json={
            "category_id": category.json()["id"],
            "period": "2026-11",
            "limit_amount": "100.00",
        },
    )
    assert budget.status_code == 201
    assert budget.json()["spent_amount"] == "0.00"
