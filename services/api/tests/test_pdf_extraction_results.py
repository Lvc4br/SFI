from sfi_api.models.pdf_extraction_result import PdfExtractionResult


def test_pdf_extraction_result_is_review_only_and_tenant_scoped() -> None:
    table = PdfExtractionResult.__table__

    assert {"job_id", "user_id", "private_object_id", "lease_token"} <= set(table.columns.keys())
    assert table.c.job_id.unique is True
    assert table.c.extracted_text.nullable is False
    assert table.c.status.server_default.arg == "pending_review"

    constraint_sql = {str(constraint.sqltext) for constraint in table.constraints if hasattr(constraint, "sqltext")}
    assert any("pending_review" in sql and "accepted" in sql and "rejected" in sql for sql in constraint_sql)
    assert any("char_count" in sql and "400000" in sql for sql in constraint_sql)
    assert any("reviewed_at" in sql and "pending_review" in sql for sql in constraint_sql)
    assert any("length(extracted_text)" in sql and "400000" in sql for sql in constraint_sql)
    assert any("parser_metadata" in sql and "65536" in sql for sql in constraint_sql)


def test_pdf_extraction_result_keeps_audit_fields() -> None:
    columns = PdfExtractionResult.__table__.columns

    assert "created_at" in columns
    assert "reviewed_at" in columns
    assert "content_sha256" in columns
    assert "parser_version" in columns
