from collections.abc import AsyncIterator

from sqlalchemy import event, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from sfi_api.config import get_settings


@event.listens_for(Session, "after_begin")
def _apply_row_level_security_context(session, transaction, connection):
    user_id = session.info.get("user_id")
    if user_id is not None and connection.dialect.name == "postgresql":
        connection.execute(
            text("SELECT set_config('app.user_id', :user_id, true)"),
            {"user_id": str(user_id)},
        )


settings = get_settings()
_engine = None
_session_factory = None


def _async_database_url(value: str):
    url = make_url(value)
    if url.drivername in {"postgres", "postgresql"}:
        url = url.set(drivername="postgresql+asyncpg")
    query = dict(url.query)
    sslmode = query.pop("sslmode", None)
    if sslmode and "ssl" not in query:
        query["ssl"] = sslmode
    query.pop("channel_binding", None)
    return url.set(query=query)


def _is_neon_pooler_url(value: str) -> bool:
    url = make_url(value)
    return bool(url.host and "-pooler" in url.host.lower())


if settings.database_url:
    database_url = _async_database_url(settings.database_url)
    connect_args = (
        {"statement_cache_size": 0}
        if _is_neon_pooler_url(settings.database_url)
        else {}
    )
    _engine = create_async_engine(
        database_url,
        pool_pre_ping=True,
        pool_recycle=300,
        connect_args=connect_args,
    )
    if settings.database_runtime_role:
        runtime_role = settings.database_runtime_role

        @event.listens_for(_engine.sync_engine, "connect")
        def _set_runtime_role(dbapi_connection, connection_record):
            dbapi_connection.run_async(
                lambda connection: connection.execute(f'SET ROLE "{runtime_role}"')
            )

    _session_factory = async_sessionmaker(
        _engine,
        expire_on_commit=False,
    )


async def get_session() -> AsyncIterator[AsyncSession]:
    if _session_factory is None:
        raise RuntimeError("SFI_DATABASE_URL não foi configurada.")
    async with _session_factory() as session:
        yield session


async def check_database() -> bool:
    if _engine is None:
        return False
    async with _engine.connect() as connection:
        await connection.execute(text("SELECT 1"))
    return True


async def dispose_database() -> None:
    if _engine is not None:
        await _engine.dispose()
