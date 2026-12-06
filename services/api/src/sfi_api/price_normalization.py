import unicodedata
from decimal import Decimal, ROUND_HALF_UP, localcontext

NORMALIZED_SCALE = Decimal("0.000001")
PRICE_SCALE = Decimal("0.000000000001")
COUNT_UNITS = {
    "UN",
    "UND",
    "UNID",
    "UNIDADE",
    "UNIDADES",
    "PC",
    "PCA",
    "PÇ",
    "PECA",
    "PECAS",
    "CX",
    "CAIXA",
    "CAIXAS",
    "PCT",
    "PACOTE",
    "PACOTES",
    "FD",
    "FARDO",
    "FARDOS",
}
UNIT_FACTORS = {
    "KG": ("g", Decimal("1000")),
    "G": ("g", Decimal("1")),
    "GR": ("g", Decimal("1")),
    "GRAMA": ("g", Decimal("1")),
    "GRAMAS": ("g", Decimal("1")),
    "L": ("ml", Decimal("1000")),
    "LT": ("ml", Decimal("1000")),
    "LITRO": ("ml", Decimal("1000")),
    "LITROS": ("ml", Decimal("1000")),
    "ML": ("ml", Decimal("1")),
    "MLT": ("ml", Decimal("1")),
}


def canonical_package_unit(package_unit: str) -> tuple[str, Decimal]:
    if package_unit in {"kg", "g"}:
        return "g", Decimal("1000") if package_unit == "kg" else Decimal("1")
    if package_unit in {"l", "ml"}:
        return "ml", Decimal("1000") if package_unit == "l" else Decimal("1")
    return "un", Decimal("1")


def normalize_package_quantity(
    package_quantity: Decimal,
    package_unit: str,
    purchase_quantity: Decimal,
) -> tuple[Decimal, str]:
    normalized_unit, factor = canonical_package_unit(package_unit)
    normalized_quantity = (
        package_quantity * purchase_quantity * factor
    ).quantize(NORMALIZED_SCALE)
    return normalized_quantity, normalized_unit


def _clean_fiscal_unit(value: str | None) -> str:
    if not value:
        return ""
    normalized = unicodedata.normalize("NFKD", value.strip().upper())
    return "".join(
        character
        for character in normalized
        if not unicodedata.combining(character)
    ).replace(".", "").replace(" ", "")


def normalize_fiscal_quantity(
    quantity: Decimal,
    source_unit: str | None,
    package_quantity: Decimal,
    package_unit: str,
) -> tuple[Decimal, str]:
    unit = _clean_fiscal_unit(source_unit)
    package_normalized_unit, package_factor = canonical_package_unit(package_unit)
    if unit in COUNT_UNITS:
        raw_quantity = quantity * package_quantity * package_factor
        normalized_quantity = raw_quantity.quantize(NORMALIZED_SCALE)
        if normalized_quantity != raw_quantity:
            raise ValueError(
                "A quantidade fiscal excede a precisão suportada para comparação."
            )
        return normalized_quantity, package_normalized_unit

    source = UNIT_FACTORS.get(unit)
    if source is None:
        raise ValueError("Unidade fiscal não reconhecida para comparação.")
    source_normalized_unit, source_factor = source
    if source_normalized_unit != package_normalized_unit:
        raise ValueError("Unidade fiscal incompatível com a apresentação selecionada.")
    raw_quantity = quantity * source_factor
    normalized_quantity = raw_quantity.quantize(NORMALIZED_SCALE)
    if normalized_quantity != raw_quantity:
        raise ValueError(
            "A quantidade fiscal excede a precisão suportada para comparação."
        )
    return normalized_quantity, source_normalized_unit


def calculate_normalized_unit_price(
    total_price: Decimal,
    normalized_quantity: Decimal,
) -> Decimal:
    if normalized_quantity <= 0 or total_price <= 0:
        raise ValueError("Preço e quantidade normalizada precisam ser positivos.")
    with localcontext() as context:
        context.prec = 40
        return (total_price / normalized_quantity).quantize(
            PRICE_SCALE,
            rounding=ROUND_HALF_UP,
        )
