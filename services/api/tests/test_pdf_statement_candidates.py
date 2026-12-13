from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from sfi_api.pdf_statement_candidates import extract_pdf_statement_candidates


def test_extracts_only_explicitly_signed_or_directional_rows():
    text = "\n".join([
        "10/12/2026 MERCADO CENTRAL - R$ 123,45",
        "11/12/2026 SALARIO ACME + 5.000,00",
        "12/12/2026 PIX ENVIADO 100,00 D",
        "13/12/2026 PIX RECEBIDO 200,00 C",
        "14/12/2026 TARIFA 5,00",
        "15/12/2026 SALDO ANTERIOR - 100,00",
        "Data Histórico Valor",
    ])

    candidates = extract_pdf_statement_candidates(
        text,
        job_id="job-1",
        timezone=ZoneInfo("America/Sao_Paulo"),
    )

    assert len(candidates) == 4
    assert [item["transaction_type"] for item in candidates] == [
        "expense",
        "income",
        "expense",
        "income",
    ]
    assert [item["amount"] for item in candidates] == [
        Decimal("123.45"),
        Decimal("5000.00"),
        Decimal("100.00"),
        Decimal("200.00"),
    ]
    assert candidates[0]["occurred_at"].hour == 15
    assert len(candidates[0]["candidate_id"]) == 64


def test_candidate_parser_preserves_identical_statement_lines():
    line = "10/12/2026 MERCADO CENTRAL - 123,45"
    candidates = extract_pdf_statement_candidates(
        line + "\n" + line,
        job_id="job-2",
        timezone=ZoneInfo("UTC"),
    )

    assert len(candidates) == 2
    assert candidates[0]["candidate_id"] != candidates[1]["candidate_id"]
    assert candidates[0]["line_number"] != candidates[1]["line_number"]


def test_candidate_parser_rejects_direction_conflicts_and_unsupported_amounts():
    text = "\n".join([
        "10/12/2026 MERCADO - 123,45 C",
        "11/12/2026 MERCADO 0,00 D",
        "12/12/2026 MERCADO 123,456 D",
        "13/12/2026 MERCADO 123,45",
    ])

    candidates = extract_pdf_statement_candidates(
        text,
        job_id="job-3",
        timezone=ZoneInfo("UTC"),
    )

    assert candidates == []


def test_candidate_parser_rejects_excessive_text_or_candidate_count():
    with pytest.raises(ValueError, match="pdf_statement_too_many_lines"):
        extract_pdf_statement_candidates(
            "\n".join(["header"] * 10_001),
            job_id="job-4",
            timezone=ZoneInfo("UTC"),
        )

    text = "\n".join([
        "10/12/2026 MERCADO - 1,00",
        "11/12/2026 MERCADO - 2,00",
    ])
    with pytest.raises(ValueError, match="pdf_statement_too_many_candidates"):
        extract_pdf_statement_candidates(
            text,
            job_id="job-5",
            timezone=ZoneInfo("UTC"),
            max_candidates=1,
        )


def test_pdf_candidate_fingerprint_matches_existing_reconciliation_imports():
    import uuid
    from datetime import UTC, datetime
    from decimal import Decimal

    from sfi_api.routers.jobs import _pdf_candidate_fingerprint
    from sfi_api.routers.reconciliation import _fingerprint

    account_id = uuid.uuid4()
    occurred_at = datetime(2026, 12, 10, 15, tzinfo=UTC)
    description = "Mercado Central"
    amount = Decimal("123.45")

    assert _pdf_candidate_fingerprint(
        account_id, occurred_at, description, "expense", amount
    ) == _fingerprint(
        account_id, None, occurred_at, description, "expense", amount
    )


def test_candidate_parser_skips_malformed_unicode_rows():
    malformed = "10/12/2026 MERCADO \ud800 - 1,00"
    candidates = extract_pdf_statement_candidates(
        malformed,
        job_id="job-unicode",
        timezone=ZoneInfo("UTC"),
    )
    assert candidates == []


def test_candidate_parser_skips_control_characters():
    malformed = "10/12/2026 MERCADO \x01 CENTRAL - 1,00"
    candidates = extract_pdf_statement_candidates(
        malformed,
        job_id="job-control",
        timezone=ZoneInfo("UTC"),
    )
    assert candidates == []
