import asyncio

import httpx


async def register(client: httpx.AsyncClient, email: str) -> dict:
    response = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "SenhaTeste123"},
    )
    assert response.status_code == 201
    return response.json()


async def parallel_posts(
    client: httpx.AsyncClient, path: str, headers: dict, payload: dict
):
    return await asyncio.gather(
        client.post(path, headers=headers, json=payload),
        client.post(path, headers=headers, json=payload),
    )


async def parallel_posts_with_params(
    client: httpx.AsyncClient, path: str, headers: dict, params: dict
):
    return await asyncio.gather(
        client.post(path, headers=headers, params=params),
        client.post(path, headers=headers, params=params),
    )


def test_postgres_concurrent_transaction_retries_create_one_row(postgres_test_runner):
    async def scenario(client):
        session = await register(client, "pg-transaction-retry@example.com")
        headers = {"Authorization": f"Bearer {session['access_token']}"}
        account = await client.post(
            "/api/v1/finance/accounts",
            headers=headers,
            json={"name": "Conta", "account_type": "checking"},
        )
        payload = {
            "account_id": account.json()["id"],
            "transaction_type": "expense",
            "amount": "35.00",
            "description": "Despesa concorrente",
            "idempotency_key": "postgres-concurrent-transaction-001",
        }

        responses = await parallel_posts(
            client, "/api/v1/finance/transactions", headers, payload
        )

        assert sorted(response.status_code for response in responses) == [200, 201]
        assert len({response.json()["id"] for response in responses}) == 1
        listing = await client.get("/api/v1/finance/transactions", headers=headers)
        assert listing.status_code == 200
        assert len(listing.json()) == 1

    postgres_test_runner(scenario)


def test_postgres_concurrent_transaction_reversals_create_one_compensation(
    postgres_test_runner,
):
    async def scenario(client):
        session = await register(client, "pg-reversal-retry@example.com")
        headers = {"Authorization": f"Bearer {session['access_token']}"}
        account = await client.post(
            "/api/v1/finance/accounts",
            headers=headers,
            json={"name": "Conta", "account_type": "checking"},
        )
        original = await client.post(
            "/api/v1/finance/transactions",
            headers=headers,
            json={
                "account_id": account.json()["id"],
                "transaction_type": "expense",
                "amount": "45.00",
                "description": "Despesa para estornar",
                "idempotency_key": "postgres-reversal-original-001",
            },
        )
        path = f"/api/v1/finance/transactions/{original.json()['id']}/reverse"
        payload = {"idempotency_key": "postgres-concurrent-reversal-001"}

        responses = await parallel_posts_with_params(client, path, headers, payload)

        assert sorted(response.status_code for response in responses) == [200, 201]
        assert len({response.json()["reversal_transaction"]["id"] for response in responses}) == 1
        listing = await client.get("/api/v1/finance/transactions", headers=headers)
        assert listing.status_code == 200
        assert len(listing.json()) == 2

    postgres_test_runner(scenario)


def test_postgres_concurrent_transfer_reversals_are_atomic_and_idempotent(
    postgres_test_runner,
):
    async def scenario(client):
        session = await register(client, "pg-transfer-retry@example.com")
        headers = {"Authorization": f"Bearer {session['access_token']}"}
        source = await client.post(
            "/api/v1/finance/accounts",
            headers=headers,
            json={"name": "Origem", "account_type": "checking"},
        )
        destination = await client.post(
            "/api/v1/finance/accounts",
            headers=headers,
            json={"name": "Destino", "account_type": "savings"},
        )
        transfer = await client.post(
            "/api/v1/finance/transfers",
            headers=headers,
            json={
                "source_account_id": source.json()["id"],
                "destination_account_id": destination.json()["id"],
                "amount": "60.00",
                "description": "Transferência concorrente",
                "idempotency_key": "postgres-transfer-create-001",
            },
        )
        path = f"/api/v1/finance/transfers/{transfer.json()['id']}/reverse"
        payload = {"idempotency_key": "postgres-concurrent-transfer-reversal-001"}

        responses = await parallel_posts_with_params(client, path, headers, payload)

        assert sorted(response.status_code for response in responses) == [200, 201]
        assert len({response.json()["reversal_id"] for response in responses}) == 1
        listing = await client.get("/api/v1/finance/transactions", headers=headers)
        assert listing.status_code == 200
        assert len(listing.json()) == 4

    postgres_test_runner(scenario)



def test_postgres_concurrent_transfer_creation_is_atomic_and_idempotent(
    postgres_test_runner,
):
    async def scenario(client):
        session = await register(client, "pg-transfer-create@example.com")
        headers = {"Authorization": f"Bearer {session['access_token']}"}
        source = await client.post(
            "/api/v1/finance/accounts",
            headers=headers,
            json={"name": "Origem", "account_type": "checking"},
        )
        destination = await client.post(
            "/api/v1/finance/accounts",
            headers=headers,
            json={"name": "Destino", "account_type": "savings"},
        )
        payload = {
            "source_account_id": source.json()["id"],
            "destination_account_id": destination.json()["id"],
            "amount": "60.00",
            "description": "Transferência concorrente",
            "idempotency_key": "postgres-transfer-concurrent-create-001",
        }

        responses = await parallel_posts(
            client, "/api/v1/finance/transfers", headers, payload
        )

        assert sorted(response.status_code for response in responses) == [200, 201]
        assert len({response.json()["id"] for response in responses}) == 1
        listing = await client.get("/api/v1/finance/transactions", headers=headers)
        assert listing.status_code == 200
        assert len(listing.json()) == 2

    postgres_test_runner(scenario)



def test_postgres_concurrent_shopping_completion_creates_one_expense(postgres_test_runner):
    async def scenario(client):
        session = await register(client, "pg-shopping-complete@example.com")
        headers = {"Authorization": f"Bearer {session['access_token']}"}
        account = await client.post(
            "/api/v1/finance/accounts",
            headers=headers,
            json={"name": "Conta", "account_type": "checking"},
        )
        shopping_list = await client.post(
            "/api/v1/planning/shopping-lists",
            headers=headers,
            json={"name": "Compras"},
        )
        item = await client.post(
            f"/api/v1/planning/shopping-lists/{shopping_list.json()['id']}/items",
            headers=headers,
            json={"name": "Arroz", "quantity": "2"},
        )
        path = (
            f"/api/v1/planning/shopping-lists/{shopping_list.json()['id']}"
            f"/items/{item.json()['id']}/complete"
        )
        payload = {
            "account_id": account.json()["id"],
            "actual_total": "18.00",
            "idempotency_key": "postgres-shopping-complete-001",
        }

        responses = await parallel_posts(client, path, headers, payload)

        assert [response.status_code for response in responses] == [200, 200]
        assert len({response.json()["expense_transaction_id"] for response in responses}) == 1
        listing = await client.get("/api/v1/finance/transactions", headers=headers)
        assert listing.status_code == 200
        assert len(listing.json()) == 1

    postgres_test_runner(scenario)
