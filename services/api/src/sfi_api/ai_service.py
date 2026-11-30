import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx

from sfi_api.config import Settings


class AIProviderError(RuntimeError):
    pass


async def generate_budget_insight(
    settings: Settings,
    monthly_totals: list[dict[str, str]],
) -> str:
    if not settings.ai_enabled or not settings.ai_api_key or not settings.ai_model:
        raise AIProviderError("O recurso de IA não está configurado.")
    payload = {
        "model": settings.ai_model,
        "store": False,
        "max_output_tokens": 700,
        "instructions": (
            "Você é um assistente de organização financeira pessoal. "
            "Analise somente os totais agregados fornecidos, sem inferir dados ausentes. "
            "Responda em português brasileiro com: resumo, até três observações objetivas "
            "e até três ações práticas de orçamento. Não recomende compra ou venda de ativos, "
            "não prometa retornos, não invente valores e deixe claro quando a amostra for limitada. "
            "Os dados não incluem necessariamente todas as contas ou despesas do usuário."
        ),
        "input": json.dumps(
            {"period_days": 90, "monthly_totals": monthly_totals},
            ensure_ascii=False,
            separators=(",", ":"),
        ),
    }
    headers = {
        "Authorization": f"Bearer {settings.ai_api_key}",
        "Content-Type": "application/json",
    }
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(30.0)) as client:
            response = await client.post(settings.ai_base_url, headers=headers, json=payload)
            response.raise_for_status()
            body = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise AIProviderError("Não foi possível obter uma análise do provedor de IA.") from exc

    output = body.get("output", [])
    text_parts = [
        part.get("text", "")
        for item in output
        if item.get("type") == "message"
        for part in item.get("content", [])
        if part.get("type") == "output_text" and isinstance(part.get("text"), str)
    ]
    result = "\n".join(part.strip() for part in text_parts if part.strip())
    if not result:
        raise AIProviderError("O provedor de IA não retornou uma resposta textual.")
    return result
