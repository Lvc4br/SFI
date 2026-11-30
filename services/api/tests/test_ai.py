from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from sfi_api.routers import ai as ai_router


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


def test_ai_insights_require_explicit_user_consent(client: TestClient) -> None:
    headers = register(client, "ai-consent@example.com")
    consent = client.get("/api/v1/ai/consent", headers=headers)
    assert consent.status_code == 200
    assert consent.json()["data_sharing_consent"] is False
    blocked = client.post("/api/v1/ai/insights", headers=headers)
    assert blocked.status_code == 403


def test_ai_insights_send_only_aggregated_totals_after_consent(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = register(client, "ai-insights@example.com")
    account_id = create_account(client, headers)
    now = datetime.now(UTC).isoformat()
    for transaction_type, amount, key in (
        ("income", "3000.00", "ai-income-key-0001"),
        ("expense", "1200.00", "ai-expense-key-0001"),
    ):
        response = client.post(
            "/api/v1/finance/transactions",
            headers=headers,
            json={
                "account_id": account_id,
                "transaction_type": transaction_type,
                "amount": amount,
                "description": "Descrição privada que não deve ser enviada",
                "occurred_at": now,
                "idempotency_key": key,
            },
        )
        assert response.status_code == 201

    consent = client.put(
        "/api/v1/ai/consent",
        headers=headers,
        json={"data_sharing_consent": True},
    )
    assert consent.status_code == 200
    assert consent.json()["data_sharing_consent"] is True

    captured: dict[str, object] = {}

    async def fake_generate(settings, monthly_totals):
        captured["totals"] = monthly_totals
        return "Resumo agregado de teste."

    monkeypatch.setattr(
        ai_router,
        "get_settings",
        lambda: SimpleNamespace(ai_enabled=True, ai_api_key="test-secret", ai_model="test-model"),
    )
    monkeypatch.setattr(ai_router, "generate_budget_insight", fake_generate)

    response = client.post("/api/v1/ai/insights", headers=headers)
    assert response.status_code == 200
    assert response.json()["insight"] == "Resumo agregado de teste."
    assert response.json()["model"] == "test-model"
    totals = captured["totals"]
    assert len(totals) == 1
    assert totals[0]["income"] == "3000.00"
    assert totals[0]["expense"] == "1200.00"
    assert "Descrição privada" not in str(totals)
    limited = client.post("/api/v1/ai/insights", headers=headers)
    assert limited.status_code == 429



def test_cors_allows_ai_consent_put_preflight(client: TestClient) -> None:
    response = client.options(
        "/api/v1/ai/consent",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "PUT",
            "Access-Control-Request-Headers": "content-type,authorization",
        },
    )
    assert response.status_code == 200
    assert "PUT" in response.headers["access-control-allow-methods"]
