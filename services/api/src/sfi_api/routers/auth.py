import hashlib
import logging
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

import jwt
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from sfi_api.config import get_settings
from sfi_api.database import (
    get_session,
    set_auth_email_context,
    set_password_reset_context,
    set_refresh_token_context,
    set_tenant_context,
)
from sfi_api.dependencies import get_current_user
from sfi_api.email import send_password_reset_email
from sfi_api.models.password_reset_token import PasswordResetToken
from sfi_api.models.refresh_token import RefreshToken
from sfi_api.models.revoked_access_token import RevokedAccessToken
from sfi_api.models.user import User
from sfi_api.rate_limit import enforce_rate_limit, request_client_identifier
from sfi_api.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    LogoutRequest,
    PasswordForgotRequest,
    PasswordResetRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from sfi_api.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    jwt_is_configured,
    verify_password,
)
from sfi_api.session_security import create_csrf_token, verify_csrf_token


router = APIRouter(prefix="/auth", tags=["authentication"])
logger = logging.getLogger(__name__)
_bearer = HTTPBearer(auto_error=False)


def _hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _new_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def _refresh_expiration() -> datetime:
    return datetime.now(UTC) + timedelta(days=get_settings().refresh_token_days)


async def _token_response(
    user: User,
    session: AsyncSession,
    family_id: uuid.UUID | None = None,
) -> TokenResponse:
    access_token, expires_in = create_access_token(str(user.id), user.token_version)
    refresh_token = _new_refresh_token()
    await set_refresh_token_context(session, _hash_refresh_token(refresh_token))
    session.add(
        RefreshToken(
            user_id=user.id,
            family_id=family_id or uuid.uuid4(),
            token_hash=_hash_refresh_token(refresh_token),
            expires_at=_refresh_expiration(),
        )
    )
    await session.commit()
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=expires_in,
        user=UserResponse.model_validate(user),
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(
    request: Request,
    payload: RegisterRequest,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> TokenResponse:
    if not jwt_is_configured():
        raise HTTPException(status_code=503, detail="Autenticação não configurada.")

    client_identifier = request_client_identifier(request)
    await enforce_rate_limit(
        session,
        scope="register_email_ip",
        identifier=f"{payload.email}:{client_identifier}",
        limit=5,
        window_seconds=3600,
    )
    await enforce_rate_limit(
        session,
        scope="register_ip",
        identifier=client_identifier,
        limit=20,
        window_seconds=3600,
    )
    user = User(
        id=uuid.uuid4(),
        email=payload.email,
        password_hash=hash_password(payload.password),
    )
    await set_tenant_context(session, user.id)
    session.add(user)
    try:
        await session.commit()
        await session.refresh(user)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Já existe uma conta com este e-mail.",
        ) from None
    return await _token_response(user, session)


@router.post("/login", response_model=TokenResponse)
async def login(
    request: Request,
    payload: LoginRequest,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> TokenResponse:
    if not jwt_is_configured():
        raise HTTPException(status_code=503, detail="Autenticação não configurada.")

    client_identifier = request_client_identifier(request)
    await enforce_rate_limit(
        session,
        scope="login_email_ip",
        identifier=f"{payload.email}:{client_identifier}",
        limit=10,
        window_seconds=900,
    )
    await enforce_rate_limit(
        session,
        scope="login_ip",
        identifier=client_identifier,
        limit=30,
        window_seconds=900,
    )
    await set_auth_email_context(session, payload.email)
    result = await session.execute(select(User).where(User.email == payload.email))
    user = result.scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="E-mail ou senha incorretos.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Conta desativada.")
    return await _token_response(user, session)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    request: Request,
    payload: RefreshRequest,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> TokenResponse:
    token_hash = _hash_refresh_token(payload.refresh_token)
    await enforce_rate_limit(
        session,
        scope="refresh_token",
        identifier=token_hash,
        limit=30,
        window_seconds=60,
    )
    await enforce_rate_limit(
        session,
        scope="refresh_ip",
        identifier=request_client_identifier(request),
        limit=60,
        window_seconds=60,
    )
    await set_refresh_token_context(session, token_hash)
    result = await session.execute(
        select(RefreshToken)
        .where(RefreshToken.token_hash == token_hash)
        .with_for_update()
    )
    stored = result.scalar_one_or_none()
    if stored is None:
        raise HTTPException(status_code=401, detail="Refresh token inválido ou expirado.")

    await set_tenant_context(session, stored.user_id)

    now = datetime.now(UTC)
    if stored.revoked_at is not None:
        await session.execute(
            update(RefreshToken)
            .where(
                RefreshToken.family_id == stored.family_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        await session.commit()
        raise HTTPException(status_code=401, detail="Reutilização detectada; sessão revogada.")

    expires_at = stored.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if expires_at <= now:
        raise HTTPException(status_code=401, detail="Refresh token inválido ou expirado.")

    user = await session.get(User, stored.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Sessão inválida.")

    replacement = _new_refresh_token()
    replacement_hash = _hash_refresh_token(replacement)
    stored.revoked_at = now
    stored.replaced_by_hash = replacement_hash
    session.add(
        RefreshToken(
            user_id=stored.user_id,
            family_id=stored.family_id,
            token_hash=replacement_hash,
            expires_at=_refresh_expiration(),
        )
    )
    access_token, expires_in = create_access_token(str(user.id), user.token_version)
    await session.commit()
    return TokenResponse(
        access_token=access_token,
        refresh_token=replacement,
        expires_in=expires_in,
        user=UserResponse.model_validate(user),
    )


async def _send_password_reset_email_safely(to_email: str, reset_url: str) -> None:
    try:
        await send_password_reset_email(to_email, reset_url)
    except Exception:
        logger.exception("Falha ao enviar e-mail de recuperação de senha.")



_SESSION_ACCESS_COOKIE = "sfi_access"
_SESSION_REFRESH_COOKIE = "sfi_refresh"
_SESSION_CSRF_COOKIE = "sfi_csrf"
_SESSION_ACCESS_PATH = "/api/v1"
_SESSION_REFRESH_PATH = "/api/v1/auth/session"


def _session_cookie_options() -> dict:
    settings = get_settings()
    return {
        "secure": settings.session_cookie_secure,
        "samesite": settings.session_cookie_samesite,
        "domain": settings.session_cookie_domain,
    }


def _set_session_cookies(
    response: Response, tokens: TokenResponse, csrf_token: str | None = None
) -> None:
    options = _session_cookie_options()
    response.set_cookie(
        _SESSION_ACCESS_COOKIE, tokens.access_token,
        httponly=True, path=_SESSION_ACCESS_PATH,
        max_age=tokens.expires_in, **options,
    )
    response.set_cookie(
        _SESSION_REFRESH_COOKIE, tokens.refresh_token,
        httponly=True, path=_SESSION_REFRESH_PATH,
        max_age=get_settings().refresh_token_days * 86400, **options,
    )
    csrf = csrf_token if verify_csrf_token(csrf_token, csrf_token) else create_csrf_token()
    response.set_cookie(
        _SESSION_CSRF_COOKIE, csrf, httponly=False,
        path=_SESSION_ACCESS_PATH, max_age=86400, **options,
    )


def _clear_session_cookies(response: Response) -> None:
    options = _session_cookie_options()
    response.delete_cookie(_SESSION_ACCESS_COOKIE, path=_SESSION_ACCESS_PATH, **options)
    response.delete_cookie(_SESSION_REFRESH_COOKIE, path=_SESSION_REFRESH_PATH, **options)
    # The CSRF cookie is not an authentication credential; retain it so the
    # browser can log in again without a second bootstrap request.


def _require_session_csrf(request: Request) -> None:
    settings = get_settings()
    origin = request.headers.get("origin")
    if not origin or origin not in settings.parsed_cors_origins:
        raise HTTPException(status_code=403, detail="Origem não autorizada.")
    if not verify_csrf_token(
        request.cookies.get(_SESSION_CSRF_COOKIE),
        request.headers.get("X-CSRF-Token"),
    ):
        raise HTTPException(status_code=403, detail="Validação CSRF inválida.")


@router.get("/session/csrf")
async def session_csrf(request: Request, response: Response) -> dict[str, str]:
    origin = request.headers.get("origin")
    if origin and origin not in get_settings().parsed_cors_origins:
        raise HTTPException(status_code=403, detail="Origem não autorizada.")
    existing_token = request.cookies.get(_SESSION_CSRF_COOKIE)
    token = (
        existing_token
        if verify_csrf_token(existing_token, existing_token)
        else create_csrf_token()
    )
    settings = get_settings()
    response.set_cookie(
        _SESSION_CSRF_COOKIE,
        token,
        httponly=False,
        secure=settings.session_cookie_secure,
        samesite=settings.session_cookie_samesite,
        domain=settings.session_cookie_domain,
        path=_SESSION_ACCESS_PATH,
        max_age=86400,
    )
    return {"csrf_token": token}


@router.post("/session/register", status_code=status.HTTP_201_CREATED)
async def session_register(
    request: Request,
    response: Response,
    payload: RegisterRequest,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> dict:
    _require_session_csrf(request)
    tokens = await register(request, payload, session)
    _set_session_cookies(response, tokens, request.cookies.get(_SESSION_CSRF_COOKIE))
    return {"user": tokens.user.model_dump(mode="json"), "expires_in": tokens.expires_in}


@router.post("/session/login")
async def session_login(
    request: Request,
    response: Response,
    payload: LoginRequest,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> dict:
    _require_session_csrf(request)
    tokens = await login(request, payload, session)
    _set_session_cookies(response, tokens, request.cookies.get(_SESSION_CSRF_COOKIE))
    return {"user": tokens.user.model_dump(mode="json"), "expires_in": tokens.expires_in}


@router.post("/session/refresh")
async def session_refresh(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> dict:
    _require_session_csrf(request)
    refresh_token = request.cookies.get(_SESSION_REFRESH_COOKIE)
    if not refresh_token:
        raise HTTPException(status_code=401, detail="Sessão expirada.")
    tokens = await refresh(request, RefreshRequest(refresh_token=refresh_token), session)
    _set_session_cookies(response, tokens, request.cookies.get(_SESSION_CSRF_COOKIE))
    return {"user": tokens.user.model_dump(mode="json"), "expires_in": tokens.expires_in}


@router.post("/session/logout", status_code=status.HTTP_204_NO_CONTENT)
async def session_logout(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> None:
    _require_session_csrf(request)
    refresh_token = request.cookies.get(_SESSION_REFRESH_COOKIE)
    tenant_user_id: uuid.UUID | None = None
    if refresh_token:
        token_hash = _hash_refresh_token(refresh_token)
        await set_refresh_token_context(session, token_hash)
        result = await session.execute(
            select(RefreshToken)
            .where(RefreshToken.token_hash == token_hash)
            .with_for_update()
        )
        stored = result.scalar_one_or_none()
        if stored is not None:
            tenant_user_id = stored.user_id
            await set_tenant_context(session, stored.user_id)
            await session.execute(
                update(RefreshToken)
                .where(
                    RefreshToken.family_id == stored.family_id,
                    RefreshToken.user_id == stored.user_id,
                    RefreshToken.revoked_at.is_(None),
                )
                .values(revoked_at=datetime.now(UTC))
            )

    access_token = request.cookies.get(_SESSION_ACCESS_COOKIE)
    if access_token:
        try:
            access_payload = decode_access_token(access_token)
            access_user_id = uuid.UUID(access_payload["sub"])
        except (jwt.PyJWTError, ValueError, KeyError):
            access_payload = None
            access_user_id = None
        if (
            access_payload is not None
            and access_user_id is not None
            and (tenant_user_id is None or tenant_user_id == access_user_id)
        ):
            if tenant_user_id is None:
                await set_tenant_context(session, access_user_id)
            session.add(
                RevokedAccessToken(
                    user_id=access_user_id,
                    jti=access_payload["jti"],
                    expires_at=datetime.fromtimestamp(access_payload["exp"], UTC),
                )
            )

    if tenant_user_id is not None or access_token:
        await session.commit()
    _clear_session_cookies(response)


@router.post("/password/forgot", status_code=status.HTTP_202_ACCEPTED)
async def forgot_password(
    request: Request,
    payload: PasswordForgotRequest,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> dict[str, str]:
    client_identifier = request_client_identifier(request)
    await enforce_rate_limit(
        session,
        scope="password_forgot_email_ip",
        identifier=f"{payload.email}:{client_identifier}",
        limit=3,
        window_seconds=3600,
    )
    await enforce_rate_limit(
        session,
        scope="password_forgot_ip",
        identifier=client_identifier,
        limit=10,
        window_seconds=3600,
    )
    await set_auth_email_context(session, payload.email)
    result = await session.execute(select(User).where(User.email == payload.email))
    user = result.scalar_one_or_none()
    settings = get_settings()
    smtp_configured = all(
        (
            settings.smtp_host,
            settings.smtp_username,
            settings.smtp_password,
            settings.smtp_from_email,
            settings.frontend_base_url,
        )
    )

    if user is not None and smtp_configured:
        await set_tenant_context(session, user.id)
        now = datetime.now(UTC)
        await session.execute(
            update(PasswordResetToken)
            .where(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.used_at.is_(None),
            )
            .values(used_at=now)
        )
        raw_token = secrets.token_urlsafe(48)
        token_hash = _hash_refresh_token(raw_token)
        await set_password_reset_context(session, token_hash)
        reset_token = PasswordResetToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=now + timedelta(minutes=30),
        )
        session.add(reset_token)
        await session.commit()

        reset_url = (
            f"{settings.frontend_base_url.rstrip('/')}/redefinir-senha"
            f"?token={quote(raw_token, safe='')}"
        )
        background_tasks.add_task(
            _send_password_reset_email_safely,
            user.email,
            reset_url,
        )
    elif user is not None:
        logger.warning("Recuperação de senha solicitada sem provedor SMTP configurado.")

    return {
        "message": "Se o e-mail estiver cadastrado, enviaremos instruções para redefinir a senha."
    }


@router.post("/password/reset")
async def reset_password(
    request: Request,
    payload: PasswordResetRequest,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> dict[str, str]:
    await enforce_rate_limit(
        session,
        scope="password_reset_ip",
        identifier=request_client_identifier(request),
        limit=10,
        window_seconds=3600,
    )
    token_hash = _hash_refresh_token(payload.token)
    await set_password_reset_context(session, token_hash)
    result = await session.execute(
        select(PasswordResetToken)
        .where(PasswordResetToken.token_hash == token_hash)
        .with_for_update()
    )
    reset_token = result.scalar_one_or_none()
    now = datetime.now(UTC)
    if reset_token is None or reset_token.used_at is not None:
        raise HTTPException(status_code=400, detail="Token de redefinição inválido ou expirado.")

    expires_at = reset_token.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if expires_at <= now:
        raise HTTPException(status_code=400, detail="Token de redefinição inválido ou expirado.")

    await set_tenant_context(session, reset_token.user_id)
    user = await session.get(User, reset_token.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=400, detail="Token de redefinição inválido ou expirado.")
    if verify_password(payload.new_password, user.password_hash):
        raise HTTPException(
            status_code=422,
            detail="A nova senha deve ser diferente da senha atual.",
        )

    reset_token.used_at = now
    user.password_hash = hash_password(payload.new_password)
    user.token_version += 1
    await session.execute(
        update(RefreshToken)
        .where(
            RefreshToken.user_id == user.id,
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    await session.commit()
    return {"message": "Senha redefinida. Entre novamente com a nova senha."}


@router.get("/me", response_model=UserResponse)
async def me(user: User = Depends(get_current_user)) -> UserResponse:  # noqa: B008
    return UserResponse.model_validate(user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    payload: LogoutRequest | None = None,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> None:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Autenticação necessária.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_payload = decode_access_token(credentials.credentials)
    revoked_token = RevokedAccessToken(
        user_id=user.id,
        jti=access_payload["jti"],
        expires_at=datetime.fromtimestamp(access_payload["exp"], UTC),
    )
    session.add(revoked_token)

    if payload is not None and payload.refresh_token is not None:
        refresh_result = await session.execute(
            select(RefreshToken).where(
                RefreshToken.token_hash == _hash_refresh_token(payload.refresh_token),
                RefreshToken.user_id == user.id,
            ).with_for_update()
        )
        refresh_record = refresh_result.scalar_one_or_none()
        if refresh_record is not None:
            await session.execute(
                update(RefreshToken)
                .where(
                    RefreshToken.family_id == refresh_record.family_id,
                    RefreshToken.user_id == user.id,
                    RefreshToken.revoked_at.is_(None),
                )
                .values(revoked_at=datetime.now(UTC))
            )

    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Este token já foi revogado.",
        ) from None


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    request: Request,
    response: Response,
    payload: ChangePasswordRequest,
    user: User = Depends(get_current_user),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> None:
    await enforce_rate_limit(
        session,
        scope="password_change_user",
        identifier=str(user.id),
        limit=5,
        window_seconds=900,
    )
    await enforce_rate_limit(
        session,
        scope="password_change_ip",
        identifier=request_client_identifier(request),
        limit=10,
        window_seconds=900,
    )
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Senha atual incorreta.",
        )
    if verify_password(payload.new_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A nova senha deve ser diferente da senha atual.",
        )

    now = datetime.now(UTC)
    user.password_hash = hash_password(payload.new_password)
    user.token_version += 1
    await session.execute(
        update(RefreshToken)
        .where(
            RefreshToken.user_id == user.id,
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    await session.commit()
    _clear_session_cookies(response)


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
async def logout_all(
    response: Response,
    user: User = Depends(get_current_user),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> None:
    user.token_version += 1
    await session.execute(
        update(RefreshToken)
        .where(
            RefreshToken.user_id == user.id,
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=datetime.now(UTC))
    )
    await session.commit()
    _clear_session_cookies(response)
