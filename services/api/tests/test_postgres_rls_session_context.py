import httpx
import pytest
from sqlalchemy import select

from sfi_api.models.finance import Account


async def register(client: httpx.AsyncClient, email: str) -> dict:
    response = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "SenhaTeste123"},
    )
    assert response.status_code == 201
    return response.json()


def test_postgres_rls_context_is_refreshed_when_session_is_reused(postgres_test_runner):
    async def scenario(client, session_factory):
        first = await register(client, "rls-session-first@example.com")
        second = await register(client, "rls-session-second@example.com")

        first_headers = {"Authorization": f"Bearer {first['access_token']}"}
        second_headers = {"Authorization": f"Bearer {second['access_token']}"}

        first_account = await client.post(
            "/api/v1/finance/accounts",
            headers=first_headers,
            json={"name": "Conta privada primeira", "account_type": "checking"},
        )
        second_account = await client.post(
            "/api/v1/finance/accounts",
            headers=second_headers,
            json={"name": "Conta privada segunda", "account_type": "checking"},
        )
        assert first_account.status_code == 201
        assert second_account.status_code == 201

        async with session_factory() as session:
            # Reuse one ORM session across separate transactions, changing tenant identity.
            session.info["user_id"] = first["user"]["id"]
            visible_first = (await session.scalars(select(Account))).all()
            assert [row.name for row in visible_first] == ["Conta privada primeira"]
            await session.commit()

            session.info["user_id"] = second["user"]["id"]
            visible_second = (await session.scalars(select(Account))).all()
            assert [row.name for row in visible_second] == ["Conta privada segunda"]
            await session.rollback()

            session.info["user_id"] = first["user"]["id"]
            visible_after_rollback = (await session.scalars(select(Account))).all()
            assert [row.name for row in visible_after_rollback] == [
                "Conta privada primeira"
            ]
            await session.commit()

    postgres_test_runner(scenario)
