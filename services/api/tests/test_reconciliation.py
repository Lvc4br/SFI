import io
import zipfile
from datetime import UTC, datetime

from fastapi.testclient import TestClient


def register(test_client: TestClient, email: str) -> dict[str, str]:
    response = test_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "SenhaTeste123"},
    )
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def create_account(test_client: TestClient, headers: dict[str, str]) -> str:
    response = test_client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Conta corrente", "account_type": "checking"},
    )
    assert response.status_code == 201
    return response.json()["id"]


def create_transaction(
    test_client: TestClient,
    headers: dict[str, str],
    account_id: str,
    amount: str = "45.00",
) -> dict:
    response = test_client.post(
        "/api/v1/finance/transactions",
        headers=headers,
        json={
            "account_id": account_id,
            "transaction_type": "expense",
            "amount": amount,
            "description": "Mercado",
            "occurred_at": "2026-11-15T12:00:00-03:00",
            "idempotency_key": "reconciliation-test-transaction-001",
        },
    )
    assert response.status_code == 201
    return response.json()


def test_statement_import_is_idempotent_and_can_match_transaction(test_client: TestClient) -> None:
    headers = register(test_client, "reconciliation-basic@example.com")
    account_id = create_account(test_client, headers)
    transaction = create_transaction(test_client, headers, account_id)
    csv_content = "date;description;amount;external_id\n2026-11-15;Mercado;-45,00;BANK-001\n"

    imported = test_client.post(
        "/api/v1/reconciliation/imports/csv",
        params={"account_id": account_id, "file_name": "novembro.csv"},
        headers={**headers, "X-Timezone": "America/Sao_Paulo"},
        content=csv_content.encode(),
    )
    assert imported.status_code == 201
    assert imported.json()["rows_processed"] == 1
    assert imported.json()["created"] == 1
    assert imported.json()["skipped"] == 0

    duplicate_file = test_client.post(
        "/api/v1/reconciliation/imports/csv",
        params={"account_id": account_id, "file_name": "novembro.csv"},
        headers={**headers, "X-Timezone": "America/Sao_Paulo"},
        content=csv_content.encode(),
    )
    assert duplicate_file.status_code == 200
    assert duplicate_file.json()["created"] == 0
    assert duplicate_file.json()["skipped"] == 1

    entries = test_client.get(
        "/api/v1/reconciliation/entries",
        params={"account_id": account_id, "status": "unmatched"},
        headers=headers,
    )
    assert entries.status_code == 200
    assert len(entries.json()) == 1
    entry_id = entries.json()[0]["id"]

    candidates = test_client.get(
        f"/api/v1/reconciliation/entries/{entry_id}/candidates",
        headers=headers,
    )
    assert candidates.status_code == 200
    assert [item["id"] for item in candidates.json()] == [transaction["id"]]

    matched = test_client.post(
        f"/api/v1/reconciliation/entries/{entry_id}/match",
        headers=headers,
        json={"transaction_id": transaction["id"]},
    )
    assert matched.status_code == 200
    assert matched.json()["status"] == "matched"

    summary = test_client.get(
        "/api/v1/reconciliation/summary",
        params={"account_id": account_id},
        headers=headers,
    )
    assert summary.status_code == 200
    assert summary.json()[0]["matched"] == 1
    assert summary.json()[0]["unmatched"] == 0

    unmatched = test_client.post(
        f"/api/v1/reconciliation/entries/{entry_id}/unmatch",
        headers=headers,
    )
    assert unmatched.status_code == 200
    assert unmatched.json()["status"] == "unmatched"


def test_statement_match_rejects_wrong_amount_and_other_user(test_client: TestClient) -> None:
    owner_headers = register(test_client, "reconciliation-owner@example.com")
    other_headers = register(test_client, "reconciliation-other@example.com")
    account_id = create_account(test_client, owner_headers)
    transaction = create_transaction(test_client, owner_headers, account_id, amount="45.00")
    csv_content = "date,description,amount\n2026-11-15,Compra,-46.00\n"
    imported = test_client.post(
        "/api/v1/reconciliation/imports/csv",
        params={"account_id": account_id},
        headers={**owner_headers, "X-Timezone": "America/Sao_Paulo"},
        content=csv_content.encode(),
    )
    assert imported.status_code == 201
    entry = test_client.get("/api/v1/reconciliation/entries", headers=owner_headers).json()[0]

    foreign = test_client.get(
        f"/api/v1/reconciliation/entries/{entry['id']}/candidates",
        headers=other_headers,
    )
    assert foreign.status_code == 404
    mismatch = test_client.post(
        f"/api/v1/reconciliation/entries/{entry['id']}/match",
        headers=owner_headers,
        json={"transaction_id": transaction["id"]},
    )
    assert mismatch.status_code == 422


def test_statement_csv_validation_and_ignore(test_client: TestClient) -> None:
    headers = register(test_client, "reconciliation-validation@example.com")
    account_id = create_account(test_client, headers)
    missing_columns = test_client.post(
        "/api/v1/reconciliation/imports/csv",
        params={"account_id": account_id},
        headers=headers,
        content=b"date,amount\n2026-11-15,-10.00\n",
    )
    assert missing_columns.status_code == 422

    invalid_date = test_client.post(
        "/api/v1/reconciliation/imports/csv",
        params={"account_id": account_id},
        headers=headers,
        content=b"date,description,amount\nnot-a-date,Compra,-10.00\n",
    )
    assert invalid_date.status_code == 422

    valid = test_client.post(
        "/api/v1/reconciliation/imports/csv",
        params={"account_id": account_id},
        headers={**headers, "X-Timezone": "America/Sao_Paulo"},
        content=b"date,description,amount\n2026-11-15,Taxa banc\xc3\xa1ria,-10.00\n",
    )
    assert valid.status_code == 201
    entry = test_client.get("/api/v1/reconciliation/entries", headers=headers).json()[0]
    ignored = test_client.post(
        f"/api/v1/reconciliation/entries/{entry['id']}/ignore",
        headers=headers,
    )
    assert ignored.status_code == 200
    assert ignored.json()["status"] == "ignored"


def test_reversing_matched_transaction_reopens_statement_entry(test_client: TestClient) -> None:
    headers = register(test_client, "reconciliation-reversal@example.com")
    account_id = create_account(test_client, headers)
    transaction = create_transaction(test_client, headers, account_id)
    imported = test_client.post(
        "/api/v1/reconciliation/imports/csv",
        params={"account_id": account_id},
        headers={**headers, "X-Timezone": "America/Sao_Paulo"},
        content=b"date,description,amount,external_id\n2026-11-15,Mercado,-45.00,BANK-REV-001\n",
    )
    assert imported.status_code == 201
    entry = test_client.get("/api/v1/reconciliation/entries", headers=headers).json()[0]
    matched = test_client.post(
        f"/api/v1/reconciliation/entries/{entry['id']}/match",
        headers=headers,
        json={"transaction_id": transaction["id"]},
    )
    assert matched.status_code == 200

    reversed_response = test_client.post(
        f"/api/v1/finance/transactions/{transaction['id']}/reverse",
        headers=headers,
        params={"idempotency_key": "reconciliation-reversal-0001"},
    )
    assert reversed_response.status_code == 201
    reopened = test_client.get("/api/v1/reconciliation/entries", headers=headers).json()[0]
    assert reopened["status"] == "unmatched"
    assert reopened["matched_transaction_id"] is None


def test_statement_import_rejects_fractional_cents(test_client: TestClient) -> None:
    headers = register(test_client, "reconciliation-precision@example.com")
    account_id = create_account(test_client, headers)
    response = test_client.post(
        "/api/v1/reconciliation/imports/csv",
        params={"account_id": account_id},
        headers=headers,
        content=b"date,description,amount\n2026-11-15,Compra,-10.123\n",
    )
    assert response.status_code == 422


def test_ofx_statement_import_is_idempotent_and_preserves_bank_transaction_identity(
    test_client: TestClient,
) -> None:
    headers = register(test_client, "reconciliation-ofx@example.com")
    account_id = create_account(test_client, headers)
    ofx = b"""OFXHEADER:100
DATA:OFXSGML
VERSION:102
<OFX>
<BANKMSGSRSV1>
<STMTTRNRS>
<STMTRS>
<BANKTRANLIST>
<STMTTRN>
<TRNTYPE>DEBIT
<DTPOSTED>20261115120000[-3:GMT]
<TRNAMT>-45.00
<FITID>OFX-STATEMENT-001
<NAME>Mercado
</STMTTRN>
<STMTTRN>
<TRNTYPE>CREDIT
<DTPOSTED>20261116100000[-03:30]
<TRNAMT>1250.75
<FITID>OFX-STATEMENT-002
<NAME>Salario
</STMTTRN>
</BANKTRANLIST>
</STMTRS>
</STMTTRNRS>
</BANKMSGSRSV1>
</OFX>
"""
    imported = test_client.post(
        "/api/v1/reconciliation/imports/ofx",
        params={"account_id": account_id, "file_name": "novembro.ofx"},
        headers={**headers, "X-Timezone": "America/Sao_Paulo"},
        content=ofx,
    )
    assert imported.status_code == 201
    assert imported.json()["rows_processed"] == 2
    assert imported.json()["created"] == 2
    assert imported.json()["skipped"] == 0

    entries = test_client.get(
        "/api/v1/reconciliation/entries",
        params={"account_id": account_id, "status": "unmatched"},
        headers=headers,
    )
    assert entries.status_code == 200
    by_description = {entry["description"]: entry for entry in entries.json()}
    assert by_description["Mercado"]["transaction_type"] == "expense"
    assert by_description["Mercado"]["amount"] == "45.00"
    assert by_description["Mercado"]["external_id"] == "OFX-STATEMENT-001"
    assert by_description["Salario"]["transaction_type"] == "income"
    assert by_description["Salario"]["amount"] == "1250.75"
    # SQLite drops tzinfo on DateTime(timezone=True); PostgreSQL preserves it.
    salary_instant = datetime.fromisoformat(by_description["Salario"]["occurred_at"].replace("Z", "+00:00"))
    if salary_instant.tzinfo is None:
        salary_instant = salary_instant.replace(tzinfo=UTC)
    assert salary_instant == datetime(2026, 11, 16, 13, 30, tzinfo=UTC)

    duplicate = test_client.post(
        "/api/v1/reconciliation/imports/ofx",
        params={"account_id": account_id, "file_name": "novembro.ofx"},
        headers={**headers, "X-Timezone": "America/Sao_Paulo"},
        content=ofx,
    )
    assert duplicate.status_code == 200
    assert duplicate.json()["created"] == 0
    assert duplicate.json()["skipped"] == 2


def test_ofx_import_rejects_malformed_rows_and_unsupported_account(
    test_client: TestClient,
) -> None:
    headers = register(test_client, "reconciliation-ofx-invalid@example.com")
    account_id = create_account(test_client, headers)
    malformed = b"""OFXHEADER:100
<OFX><BANKTRANLIST><STMTTRN><DTPOSTED>20261115120000<TRNAMT>-10.00</STMTTRN></BANKTRANLIST></OFX>"""
    response = test_client.post(
        "/api/v1/reconciliation/imports/ofx",
        params={"account_id": account_id},
        headers=headers,
        content=malformed,
    )
    assert response.status_code == 422

    missing_structure = test_client.post(
        "/api/v1/reconciliation/imports/ofx",
        params={"account_id": account_id},
        headers=headers,
        content=b"not an OFX file",
    )
    assert missing_structure.status_code == 422

    credit = test_client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Cartão", "account_type": "credit"},
    )
    assert credit.status_code == 201
    unsupported = test_client.post(
        "/api/v1/reconciliation/imports/ofx",
        params={"account_id": credit.json()["id"]},
        headers=headers,
        content=b"<OFX><STMTTRN></STMTTRN></OFX>",
    )
    assert unsupported.status_code == 422


def test_ofx_import_rejects_other_users_account_and_oversized_payload(
    test_client: TestClient,
) -> None:
    owner = register(test_client, "reconciliation-ofx-owner@example.com")
    other = register(test_client, "reconciliation-ofx-other@example.com")
    account_id = create_account(test_client, owner)
    foreign = test_client.post(
        "/api/v1/reconciliation/imports/ofx",
        params={"account_id": account_id},
        headers=other,
        content=b"<OFX><STMTTRN></STMTTRN></OFX>",
    )
    assert foreign.status_code == 404

    oversized = test_client.post(
        "/api/v1/reconciliation/imports/ofx",
        params={"account_id": account_id},
        headers=owner,
        content=b"x" * (2_097_153),
    )
    assert oversized.status_code == 413



def _xlsx_fixture(*, include_headers: bool = True) -> bytes:
    output = io.BytesIO()
    shared = (
        "<sst xmlns='http://schemas.openxmlformats.org/spreadsheetml/2006/main' count='4' uniqueCount='4'>"
        "<si><t>date</t></si><si><t>description</t></si><si><t>amount</t></si><si><t>external_id</t></si>"
        "</sst>"
    )
    header = (
        "<row r='1'><c r='A1' t='s'><v>0</v></c><c r='B1' t='s'><v>1</v></c>"
        "<c r='C1' t='s'><v>2</v></c><c r='D1' t='s'><v>3</v></c></row>"
        if include_headers else
        "<row r='1'><c r='A1' t='inlineStr'><is><t>dia</t></is></c></row>"
    )
    body = (
        "<row r='2'><c r='A2'><v>46341</v></c>"
        "<c r='B2' t='inlineStr'><is><t>Mercado</t></is></c>"
        "<c r='C2'><v>-45.25</v></c><c r='D2' t='inlineStr'><is><t>XLSX-001</t></is></c></row>"
    )
    worksheet = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<worksheet xmlns='http://schemas.openxmlformats.org/spreadsheetml/2006/main'>"
        f"<sheetData>{header}{body}</sheetData></worksheet>"
    )
    workbook = (
        "<workbook xmlns='http://schemas.openxmlformats.org/spreadsheetml/2006/main' "
        "xmlns:r='http://schemas.openxmlformats.org/officeDocument/2006/relationships'>"
        "<sheets><sheet name='Extrato' sheetId='1' r:id='rId1'/></sheets></workbook>"
    )
    relationships = (
        "<Relationships xmlns='http://schemas.openxmlformats.org/package/2006/relationships'>"
        "<Relationship Id='rId1' Type='http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet' "
        "Target='worksheets/sheet1.xml'/></Relationships>"
    )
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("xl/workbook.xml", workbook)
        archive.writestr("xl/_rels/workbook.xml.rels", relationships)
        archive.writestr("xl/worksheets/sheet1.xml", worksheet)
        archive.writestr("xl/sharedStrings.xml", shared)
    return output.getvalue()


def test_xlsx_statement_import_parses_excel_serial_date_and_is_idempotent(
    test_client: TestClient,
) -> None:
    headers = register(test_client, "reconciliation-xlsx@example.com")
    account_id = create_account(test_client, headers)
    xlsx = _xlsx_fixture()
    imported = test_client.post(
        "/api/v1/reconciliation/imports/xlsx",
        params={"account_id": account_id, "file_name": "novembro.xlsx"},
        headers={**headers, "X-Timezone": "America/Sao_Paulo"},
        content=xlsx,
    )
    assert imported.status_code == 201
    assert imported.json()["rows_processed"] == 1
    assert imported.json()["created"] == 1
    entries = test_client.get(
        "/api/v1/reconciliation/entries",
        params={"account_id": account_id, "status": "unmatched"},
        headers=headers,
    )
    assert entries.status_code == 200
    entry = entries.json()[0]
    assert entry["description"] == "Mercado"
    assert entry["transaction_type"] == "expense"
    assert entry["amount"] == "45.25"
    assert entry["external_id"] == "XLSX-001"
    occurred_at = datetime.fromisoformat(entry["occurred_at"].replace("Z", "+00:00"))
    if occurred_at.tzinfo is None:
        occurred_at = occurred_at.replace(tzinfo=UTC)
    assert occurred_at == datetime(2026, 11, 11, 15, 0, tzinfo=UTC)

    duplicate = test_client.post(
        "/api/v1/reconciliation/imports/xlsx",
        params={"account_id": account_id, "file_name": "novembro.xlsx"},
        headers={**headers, "X-Timezone": "America/Sao_Paulo"},
        content=xlsx,
    )
    assert duplicate.status_code == 200
    assert duplicate.json()["created"] == 0
    assert duplicate.json()["skipped"] == 1


def test_xlsx_import_rejects_invalid_workbook_headers_and_foreign_account(
    test_client: TestClient,
) -> None:
    owner = register(test_client, "reconciliation-xlsx-owner@example.com")
    other = register(test_client, "reconciliation-xlsx-other@example.com")
    account_id = create_account(test_client, owner)
    invalid = test_client.post(
        "/api/v1/reconciliation/imports/xlsx",
        params={"account_id": account_id},
        headers=owner,
        content=b"not a zip archive",
    )
    assert invalid.status_code == 422

    missing_headers = test_client.post(
        "/api/v1/reconciliation/imports/xlsx",
        params={"account_id": account_id},
        headers=owner,
        content=_xlsx_fixture(include_headers=False),
    )
    assert missing_headers.status_code == 422

    foreign = test_client.post(
        "/api/v1/reconciliation/imports/xlsx",
        params={"account_id": account_id},
        headers=other,
        content=_xlsx_fixture(),
    )
    assert foreign.status_code == 404


def test_xlsx_import_rejects_oversized_payload_and_credit_account(
    test_client: TestClient,
) -> None:
    headers = register(test_client, "reconciliation-xlsx-limits@example.com")
    account_id = create_account(test_client, headers)
    oversized = test_client.post(
        "/api/v1/reconciliation/imports/xlsx",
        params={"account_id": account_id},
        headers=headers,
        content=b"x" * (2_097_153),
    )
    assert oversized.status_code == 413

    credit = test_client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Cartão XLSX", "account_type": "credit"},
    )
    assert credit.status_code == 201
    unsupported = test_client.post(
        "/api/v1/reconciliation/imports/xlsx",
        params={"account_id": credit.json()["id"]},
        headers=headers,
        content=_xlsx_fixture(),
    )
    assert unsupported.status_code == 422
