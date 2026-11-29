import hashlib
import hmac
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, Request
from sqlalchemy import delete, text
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from sfi_api.config import get_settings
from sfi_api.models.rate_limit_bucket import RateLimitBucket


async def enforce_rate_limit(
    session: AsyncSession,
    *,
    scope: str,
    identifier: str,
    limit: int,
    window_seconds: int,
) -> None:
    if limit < 1 or window_seconds < 1:
        raise ValueError("Limite e janela de rate limiting devem ser positivos.")

    secret = get_settings().jwt_secret_key
    if not secret:
        raise RuntimeError("JWT secret é obrigatório para gerar chaves de rate limiting.")

    digest = hmac.new(
        secret.encode("utf-8"),
        f"{scope}:{identifier.strip().lower()}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    now = datetime.now(UTC)
    window_epoch = int(now.timestamp()) // window_seconds * window_seconds
    window_start = datetime.fromtimestamp(window_epoch, UTC)
    expires_at = window_start + timedelta(seconds=window_seconds)

    dialect = session.get_bind().dialect.name
    if dialect == "postgresql":
        insert = postgres_insert
    elif dialect == "sqlite":
        insert = sqlite_insert
    else:
        raise RuntimeError(f"Dialeto não suportado para rate limiting: {dialect}")

    statement = (
        insert(RateLimitBucket)
        .values(
            key_hash=digest,
            window_start=window_start,
            hits=1,
            expires_at=expires_at,
        )
        .on_conflict_do_update(
            index_elements=[
                RateLimitBucket.key_hash,
                RateLimitBucket.window_start,
            ],
            set_={"hits": RateLimitBucket.hits + 1},
        )
        .returning(RateLimitBucket.hits)
    )
    result = await session.execute(statement)
    hits = result.scalar_one()

    if dialect == "postgresql":
        cleanup_lock = await session.scalar(
            text("SELECT pg_try_advisory_xact_lock(71011, 13)")
        )
        if cleanup_lock:
            await session.execute(
                delete(RateLimitBucket).where(RateLimitBucket.expires_at < now)
            )
    else:
        await session.execute(
            delete(RateLimitBucket).where(RateLimitBucket.expires_at < now)
        )

    await session.commit()

    if hits > limit:
        retry_after = max(1, int((expires_at - now).total_seconds()))
        raise HTTPException(
            status_code=429,
            detail="Muitas tentativas. Aguarde antes de tentar novamente.",
            headers={"Retry-After": str(retry_after)},
        )


def request_client_identifier(request: Request) -> str:
    client = request.client
    return client.host if client is not None and client.host else "unknown"
