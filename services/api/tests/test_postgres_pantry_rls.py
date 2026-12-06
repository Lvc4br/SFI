import httpx
from sqlalchemy import select

from sfi_api.models.fiscal_return import FiscalReturnReview
from sfi_api.models.pantry import (
    PantryLot,
    PantryMovement,
    PantryNotificationPreference,
    PantryOperation,
    PantryProduct,
)


def test_pantry_tables_enforce_tenant_rls(postgres_test_runner):
    async def scenario(client: httpx.AsyncClient, session_factory):
        owner = await client.post(
            "/api/v1/auth/register",
            json={"email": "pantry-rls-owner@example.com", "password": "SenhaTeste123"},
        )
        other = await client.post(
            "/api/v1/auth/register",
            json={"email": "pantry-rls-other@example.com", "password": "SenhaTeste123"},
        )
        assert owner.status_code == 201
        assert other.status_code == 201
        owner_user = owner.json()["user"]["id"]
        owner_headers = {"Authorization": f"Bearer {owner.json()['access_token']}"}
        product = await client.post(
            "/api/v1/pantry/products",
            headers=owner_headers,
            json={"name": "Produto RLS", "base_unit": "un"},
        )
        assert product.status_code == 201
        stock = await client.post(
            f"/api/v1/pantry/products/{product.json()['id']}/stock-in",
            headers=owner_headers,
            json={
                "quantity": "3.000",
                "expires_on": "2027-01-01",
                "idempotency_key": "pantry-rls-receipt-0001",
                "occurred_at": "2026-12-03T12:00:00+00:00",
            },
        )
        assert stock.status_code == 200
        preferences = await client.put(
            "/api/v1/pantry/notification-preferences",
            headers=owner_headers,
            json={
                "low_stock_enabled": False,
                "expiry_enabled": True,
                "restock_enabled": True,
                "expiry_window_days": 21,
                "consumption_window_days": 45,
                "lead_time_days": 5,
                "target_stock_days": 20,
            },
        )
        assert preferences.status_code == 200

        async with session_factory() as session:
            session.info["user_id"] = owner_user
            assert len((await session.scalars(select(PantryProduct))).all()) == 1
            assert len((await session.scalars(select(PantryLot))).all()) == 1
            assert len((await session.scalars(select(PantryOperation))).all()) == 1
            assert len((await session.scalars(select(PantryMovement))).all()) == 1
            assert (await session.scalars(select(FiscalReturnReview))).all() == []
            assert len(
                (await session.scalars(select(PantryNotificationPreference))).all()
            ) == 1
            await session.commit()

            session.info["user_id"] = other.json()["user"]["id"]
            assert (await session.scalars(select(PantryProduct))).all() == []
            assert (await session.scalars(select(PantryLot))).all() == []
            assert (await session.scalars(select(PantryOperation))).all() == []
            assert (await session.scalars(select(PantryMovement))).all() == []
            assert (await session.scalars(select(FiscalReturnReview))).all() == []
            assert (
                await session.scalars(select(PantryNotificationPreference))
            ).all() == []
            await session.rollback()

    postgres_test_runner(scenario)
