from collections import defaultdict
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sfi_api.ai_service import AIProviderError, generate_budget_insight
from sfi_api.config import get_settings
from sfi_api.database import get_session
from sfi_api.dependencies import get_current_user
from sfi_api.models.ai import UserAIPreference
from sfi_api.models.finance import Transaction
from sfi_api.models.user import User
from sfi_api.schemas.ai import AIConsentResponse, AIConsentUpdate, AIInsightResponse

router = APIRouter(prefix="/ai", tags=["ai"])


@router.get("/consent", response_model=AIConsentResponse)
async def get_ai_consent(
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> AIConsentResponse:
    preference = await session.scalar(
        select(UserAIPreference).where(UserAIPreference.user_id == user.id)
    )
    if preference is None:
        return AIConsentResponse(
            data_sharing_consent=False,
            consented_at=None,
            updated_at=None,
        )
    return AIConsentResponse(
        data_sharing_consent=preference.data_sharing_consent,
        consented_at=preference.consented_at,
        updated_at=preference.updated_at,
    )


@router.put("/consent", response_model=AIConsentResponse)
async def update_ai_consent(
    payload: AIConsentUpdate,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> AIConsentResponse:
    preference = await session.scalar(
        select(UserAIPreference).where(UserAIPreference.user_id == user.id).with_for_update()
    )
    now = datetime.now(UTC)
    if preference is None:
        preference = UserAIPreference(
            user_id=user.id,
            data_sharing_consent=payload.data_sharing_consent,
            consented_at=now if payload.data_sharing_consent else None,
            updated_at=now,
        )
        session.add(preference)
    else:
        preference.data_sharing_consent = payload.data_sharing_consent
        preference.consented_at = now if payload.data_sharing_consent else None
        preference.updated_at = now
    await session.commit()
    await session.refresh(preference)
    return AIConsentResponse(
        data_sharing_consent=preference.data_sharing_consent,
        consented_at=preference.consented_at,
        updated_at=preference.updated_at,
    )


@router.post("/insights", response_model=AIInsightResponse)
async def create_budget_insight(
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> AIInsightResponse:
    preference = await session.scalar(
        select(UserAIPreference).where(UserAIPreference.user_id == user.id).with_for_update()
    )
    if preference is None or not preference.data_sharing_consent:
        raise HTTPException(
            status_code=403,
            detail="Ative o consentimento de compartilhamento de dados para usar a análise por IA.",
        )
    settings = get_settings()
    if not settings.ai_enabled or not settings.ai_api_key or not settings.ai_model:
        raise HTTPException(
            status_code=503,
            detail="A análise por IA ainda não está configurada no servidor.",
        )

    now = datetime.now(UTC)
    last_insight_at = preference.last_insight_at
    if last_insight_at is not None and last_insight_at.tzinfo is None:
        last_insight_at = last_insight_at.replace(tzinfo=UTC)
    if last_insight_at is not None and last_insight_at > now - timedelta(minutes=1):
        raise HTTPException(
            status_code=429,
            detail="Aguarde um minuto antes de gerar outra análise.",
        )
    preference.last_insight_at = now
    await session.commit()

    start = now - timedelta(days=90)
    rows = await session.execute(
        select(
            Transaction.transaction_type,
            Transaction.currency,
            Transaction.amount,
            Transaction.occurred_at,
        )
        .where(
            Transaction.user_id == user.id,
            Transaction.occurred_at >= start,
            Transaction.transfer_id.is_(None),
        )
        .order_by(Transaction.occurred_at.desc())
        .limit(5000)
    )
    totals: dict[tuple[str, str], dict[str, Decimal]] = defaultdict(
        lambda: {"income": Decimal("0"), "expense": Decimal("0")}
    )
    for transaction_type, currency, amount, occurred_at in rows.all():
        month = occurred_at.strftime("%Y-%m")
        if transaction_type not in {"income", "expense"}:
            continue
        totals[(month, currency)][transaction_type] += amount

    monthly_totals = []
    for (month, currency), values in sorted(totals.items()):
        income = values["income"]
        expense = values["expense"]
        monthly_totals.append(
            {
                "month": month,
                "currency": currency,
                "income": str(income),
                "expense": str(expense),
                "net": str(income - expense),
            }
        )
    try:
        insight = await generate_budget_insight(settings, monthly_totals)
    except AIProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return AIInsightResponse(
        insight=insight,
        model=settings.ai_model,
        generated_at=now,
        period_days=90,
    )
