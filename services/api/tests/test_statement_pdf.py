from io import BytesIO

import pytest
from pypdf import PdfWriter

from sfi_api.statement_pdf import MAX_PDF_BYTES, MAX_PDF_PAGES, extract_pdf_text


def _pdf(*, pages: int = 1, password: str | None = None) -> bytes:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=612, height=792)
    if password:
        writer.encrypt(password)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def test_pdf_extraction_rejects_non_pdf_and_empty_payload() -> None:
    with pytest.raises(ValueError, match="assinatura"):
        extract_pdf_text(b"not a PDF")
    with pytest.raises(ValueError, match="2 MiB"):
        extract_pdf_text(b"%PDF-" + b"x" * MAX_PDF_BYTES)


def test_pdf_extraction_rejects_encrypted_documents() -> None:
    with pytest.raises(ValueError, match="senha"):
        extract_pdf_text(_pdf(password="secret"))


def test_pdf_extraction_rejects_page_count_above_limit() -> None:
    with pytest.raises(ValueError, match="30 páginas"):
        extract_pdf_text(_pdf(pages=MAX_PDF_PAGES + 1))


def test_pdf_extraction_rejects_scanned_or_textless_documents() -> None:
    with pytest.raises(ValueError, match="OCR"):
        extract_pdf_text(_pdf())
