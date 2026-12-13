from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from sfi_api.config import get_settings
from sfi_api.database import check_database, dispose_database
from sfi_api.routers.auth import router as auth_router
from sfi_api.routers.catalog import router as catalog_router
from sfi_api.routers.credit_cards import router as credit_cards_router
from sfi_api.routers.dashboard import router as dashboard_router
from sfi_api.routers.economy import router as economy_router
from sfi_api.routers.finance import router as finance_router
from sfi_api.routers.fiscal_documents import router as fiscal_documents_router
from sfi_api.routers.investment_instrument_resolution import router as investment_instrument_resolution_router
from sfi_api.routers.investment_portfolio import router as investment_portfolio_router
from sfi_api.routers.jobs import router as jobs_router
from sfi_api.routers.pantry import router as pantry_router
from sfi_api.routers.planning import router as planning_router
from sfi_api.routers.privacy import router as privacy_router
from sfi_api.routers.reconciliation import router as reconciliation_router
from sfi_api.routers.recurrence import router as recurrence_router
from sfi_api.routers.transfer_history import router as transfer_history_router
from sfi_api.routers.wealth import router as wealth_router

settings = get_settings()
docs_enabled = settings.environment.strip().lower() != "production"


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    await dispose_database()


app = FastAPI(
    title=settings.app_name,
    version="0.2.0",
    description="API central do SFI.",
    docs_url="/docs" if docs_enabled else None,
    redoc_url="/redoc" if docs_enabled else None,
    openapi_url=f"{settings.api_prefix}/openapi.json" if docs_enabled else None,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.parsed_cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "Idempotency-Key",
        "If-Match",
        "X-Timezone",
        "X-CSRF-Token",
    ],
)

@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith(settings.api_prefix):
        response.headers.setdefault("Pragma", "no-cache")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Cache-Control", "no-store")
    response.headers.setdefault(
        "Permissions-Policy",
        "camera=(), microphone=(), geolocation=()",
    )
    if settings.environment.strip().lower() == "production":
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
        )
    return response


app.include_router(auth_router, prefix=settings.api_prefix)
app.include_router(catalog_router, prefix=settings.api_prefix)
app.include_router(finance_router, prefix=settings.api_prefix)
app.include_router(fiscal_documents_router, prefix=settings.api_prefix)
app.include_router(credit_cards_router, prefix=settings.api_prefix)
app.include_router(transfer_history_router, prefix=settings.api_prefix)
app.include_router(recurrence_router, prefix=settings.api_prefix)
app.include_router(planning_router, prefix=settings.api_prefix)
app.include_router(pantry_router, prefix=settings.api_prefix)
app.include_router(privacy_router, prefix=settings.api_prefix)
app.include_router(dashboard_router, prefix=settings.api_prefix)
app.include_router(economy_router, prefix=settings.api_prefix)
app.include_router(wealth_router, prefix=settings.api_prefix)
app.include_router(investment_portfolio_router, prefix=settings.api_prefix)
app.include_router(investment_instrument_resolution_router, prefix=settings.api_prefix)
app.include_router(reconciliation_router, prefix=settings.api_prefix)
app.include_router(jobs_router, prefix=settings.api_prefix)


@app.get("/", tags=["system"])
async def root() -> dict[str, str]:
    response = {
        "name": settings.app_name,
        "status": "running",
    }
    if docs_enabled:
        response["docs"] = "/docs"
    return response


@app.get(f"{settings.api_prefix}/health/live", tags=["health"])
async def liveness() -> dict[str, str]:
    return {
        "status": "ok",
        "app": settings.app_name,
        "environment": settings.environment,
    }


@app.get(f"{settings.api_prefix}/health/ready", tags=["health"])
async def readiness() -> dict[str, str | bool]:
    if not settings.database_url:
        return {
            "status": "degraded",
            "database": "not_configured",
            "ready": False,
        }

    try:
        if not await check_database():
            raise RuntimeError("O banco de dados não está configurado para a API.")
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail={
                "status": "not_ready",
                "database": "unavailable",
            },
        ) from exc

    return {
        "status": "ok",
        "database": "connected",
        "ready": True,
    }
