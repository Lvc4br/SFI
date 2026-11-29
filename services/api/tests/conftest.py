import asyncio
import os

import httpx

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from sfi_api.config import Settings
from sfi_api.database import get_session
from sfi_api.main import app
from sfi_api.models import Base


@pytest.fixture
def test_client(tmp_path, monkeypatch):
    database_path = tmp_path / "sfi-test.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{database_path}")
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def prepare_database():
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

    asyncio.run(prepare_database())

    async def override_session():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    monkeypatch.setattr(
        "sfi_api.security.get_settings",
        lambda: Settings(jwt_secret_key="test-only-secret-key-with-at-least-32-bytes"),
    )

    with TestClient(app) as client:
        yield client

    app.dependency_overrides.clear()
    asyncio.run(engine.dispose())



@pytest.fixture
def postgres_test_runner(monkeypatch):
    database_url = os.getenv("SFI_TEST_POSTGRES_URL")
    if not database_url:
        pytest.skip("SFI_TEST_POSTGRES_URL não configurada.")

    monkeypatch.setattr(
        "sfi_api.security.get_settings",
        lambda: Settings(jwt_secret_key="test-only-secret-key-with-at-least-32-bytes"),
    )

    def run_scenario(scenario):
        async def execute():
            engine = create_async_engine(database_url, pool_size=5, max_overflow=5)
            factory = async_sessionmaker(engine, expire_on_commit=False)

            async def reset_database():
                async with engine.begin() as connection:
                    await connection.run_sync(Base.metadata.drop_all)
                    await connection.run_sync(Base.metadata.create_all)

            await reset_database()

            async def override_session():
                async with factory() as session:
                    yield session

            app.dependency_overrides[get_session] = override_session
            try:
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app),
                    base_url="http://test",
                ) as client:
                    await scenario(client)
            finally:
                app.dependency_overrides.clear()
                async with engine.begin() as connection:
                    await connection.run_sync(Base.metadata.drop_all)
                await engine.dispose()

        asyncio.run(execute())

    return run_scenario
