import uuid

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sfi_api.config import get_settings
from sfi_api.database import get_session, set_tenant_context
from sfi_api.models.revoked_access_token import RevokedAccessToken
from sfi_api.models.user import User
from sfi_api.security import decode_access_token, jwt_is_configured
from sfi_api.session_security import verify_csrf_token

_bearer = HTTPBearer(auto_error=False)


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> User:
    token = (
        credentials.credentials
        if credentials is not None
        else request.cookies.get("sfi_access")
    )
    if credentials is None and request.method.upper() not in {"GET", "HEAD", "OPTIONS"}:
        settings = get_settings()
        origin = request.headers.get("origin")
        if not origin or origin not in settings.parsed_cors_origins:
            raise HTTPException(status_code=403, detail="Origem não autorizada.")
        if not verify_csrf_token(
            request.cookies.get("sfi_csrf"),
            request.headers.get("X-CSRF-Token"),
        ):
            raise HTTPException(status_code=403, detail="Validação CSRF inválida.")
    if token is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Autenticação necessária.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not jwt_is_configured():
        raise HTTPException(status_code=503, detail="Autenticação não configurada.")

    try:
        payload = decode_access_token(token)
        user_id = uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, ValueError, KeyError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido ou expirado.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None

    await set_tenant_context(session, user_id)

    revoked = await session.scalar(
        select(RevokedAccessToken.id).where(RevokedAccessToken.jti == payload["jti"])
    )
    if revoked is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token revogado. Faça login novamente.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = await session.get(User, user_id)
    if user is None or not user.is_active or payload["ver"] != user.token_version:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuário inválido ou inativo.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user
