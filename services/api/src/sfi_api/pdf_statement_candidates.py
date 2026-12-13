import hashlib
import re
import unicodedata
from datetime import UTC, date, datetime, time
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

LINE_PATTERN = re.compile(
    r"^\s*(?P<date>\d{4}-\d{2}-\d{2}|\d{2}[/-]\d{2}[/-]\d{2,4})"
    r"\s+(?P<description>.+?)\s+"
    r"(?P<amount>[+-]?\s*(?:R\$\s*)?(?:\d{1,3}(?:\.\d{3})+|\d+)(?:[,.]\d{2}))"
    r"\s*(?P<direction>[DC])?\s*$",
    re.IGNORECASE,
)
SKIP_DESCRIPTION_TERMS = (
    "saldo anterior",
    "saldo atual",
    "saldo disponível",
    "saldo disponivel",
    "saldo final",
    "saldo inicial",
    "total de créditos",
    "total de creditos",
    "total de débitos",
    "total de debitos",
    "data histórico valor",
)


def _parse_date(raw: str, timezone: ZoneInfo) -> datetime:
    value = raw.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        parsed = date.fromisoformat(value)
    else:
        normalized = value.replace("-", "/")
        year = normalized.rsplit("/", 1)[-1]
        if len(year) == 2:
            parsed = datetime.strptime(normalized, "%d/%m/%y").date()
        else:
            parsed = datetime.strptime(normalized, "%d/%m/%Y").date()
    return datetime.combine(parsed, time(12, 0), tzinfo=timezone).astimezone(UTC)


def _parse_directional_amount(raw: str, suffix: str | None) -> tuple[str, Decimal] | None:
    value = raw.strip().replace(" ", "")
    sign = value[0] if value.startswith(("+", "-")) else ""
    value = value.lstrip("+-").replace("R$", "")
    if "," in value and "." in value:
        if value.rfind(",") > value.rfind("."):
            value = value.replace(".", "").replace(",", ".")
        else:
            value = value.replace(",", "")
    elif "," in value:
        value = value.replace(",", ".")
    try:
        amount = Decimal(value)
    except InvalidOperation:
        return None
    if (
        not amount.is_finite()
        or amount <= 0
        or amount.as_tuple().exponent < -2
        or amount.adjusted() > 15
    ):
        return None

    suffix_direction = suffix.upper() if suffix else None
    signed_direction = "D" if sign == "-" else "C" if sign == "+" else None
    if signed_direction and suffix_direction and signed_direction != suffix_direction:
        return None
    direction = signed_direction or suffix_direction
    if direction is None:
        return None
    return ("expense" if direction == "D" else "income", amount)


def extract_pdf_statement_candidates(
    text: str,
    *,
    job_id: str,
    timezone: ZoneInfo,
    max_candidates: int = 5000,
) -> list[dict]:
    lines = text.splitlines()
    if len(lines) > 10_000:
        raise ValueError("pdf_statement_too_many_lines")

    candidates: list[dict] = []
    for line_number, raw_line in enumerate(lines, start=1):
        if not raw_line.strip() or len(raw_line) > 1000:
            continue
        match = LINE_PATTERN.match(raw_line)
        if match is None:
            continue

        description = " ".join(match.group("description").split())
        if not description or len(description) > 180:
            continue
        if any(unicodedata.category(char) in {"Cc", "Cs"} for char in description):
            continue
        normalized_description = description.casefold()
        if re.match(r"^(?:saldo|total|limite|resumo|subtotal)\b", normalized_description):
            continue
        if any(term in normalized_description for term in SKIP_DESCRIPTION_TERMS):
            continue

        amount_result = _parse_directional_amount(match.group("amount"), match.group("direction"))
        if amount_result is None:
            continue
        transaction_type, amount = amount_result
        try:
            occurred_at = _parse_date(match.group("date"), timezone)
        except (ValueError, OverflowError):
            continue

        try:
            candidate_source = f"{job_id}:{line_number}:{raw_line}".encode()
        except UnicodeEncodeError:
            continue
        candidate_id = hashlib.sha256(candidate_source).hexdigest()
        candidates.append({
            "candidate_id": candidate_id,
            "line_number": line_number,
            "occurred_at": occurred_at,
            "description": description,
            "transaction_type": transaction_type,
            "amount": amount,
            "raw_line": raw_line,
        })
        if len(candidates) > max_candidates:
            raise ValueError("pdf_statement_too_many_candidates")
    return candidates
