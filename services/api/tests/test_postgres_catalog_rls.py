import httpx
from sqlalchemy import select

from sfi_api.models.catalog import (
    CatalogPriceObservation,
    CatalogProduct,
    CatalogProductVariant,
)


def test_catalog_tables_enforce_tenant_rls(postgres_test_runner):
    async def scenario(client: httpx.AsyncClient, session_factory):
        owner = await client.post(
            "/api/v1/auth/register",
            json={"email": "catalog-rls-owner@example.com", "password": "SenhaTeste123"},
        )
        other = await client.post(
            "/api/v1/auth/register",
            json={"email": "catalog-rls-other@example.com", "password": "SenhaTeste123"},
        )
        assert owner.status_code == 201
        assert other.status_code == 201
        owner_id = owner.json()["user"]["id"]
        headers = {"Authorization": f"Bearer {owner.json()['access_token']}"}
        product = await client.post(
            "/api/v1/catalog/products",
            headers=headers,
            json={"name": "RLS arroz"},
        )
        assert product.status_code == 201
        variant = await client.post(
            f"/api/v1/catalog/products/{product.json()['id']}/variants",
            headers=headers,
            json={
                "variant_name": "Pacote 1 kg",
                "package_quantity": "1",
                "package_unit": "kg",
            },
        )
        assert variant.status_code == 201
        price = await client.post(
            f"/api/v1/catalog/products/{product.json()['id']}/variants/{variant.json()['id']}/prices",
            headers=headers,
            json={"purchase_quantity": "2", "total_price": "10.00"},
        )
        assert price.status_code == 201

        async with session_factory() as session:
            session.info["user_id"] = owner_id
            assert len((await session.scalars(select(CatalogProduct))).all()) == 1
            assert len((await session.scalars(select(CatalogProductVariant))).all()) == 1
            assert len((await session.scalars(select(CatalogPriceObservation))).all()) == 1
            await session.commit()
            session.info["user_id"] = other.json()["user"]["id"]
            assert (await session.scalars(select(CatalogProduct))).all() == []
            assert (await session.scalars(select(CatalogProductVariant))).all() == []
            assert (await session.scalars(select(CatalogPriceObservation))).all() == []
            await session.rollback()

    postgres_test_runner(scenario)
