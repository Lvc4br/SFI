"""Bounded text extraction for bank statement PDFs.

This module never executes PDF JavaScript or attempts OCR. Extracted text is
untrusted input and must be mapped and reviewed before it can become entries.
"""
from io import BytesIO

from pypdf import PdfReader
from pypdf.errors import PdfReadError

MAX_PDF_BYTES = 2_097_152
MAX_PDF_PAGES = 30
MAX_EXTRACTED_CHARACTERS = 2_000_000


def extract_pdf_text(raw: bytes) -> list[str]:
    """Extract text from a small, unencrypted PDF with a bounded page count."""
    if not raw or len(raw) > MAX_PDF_BYTES:
        raise ValueError("O PDF deve ter até 2 MiB.")
    if not raw.startswith(b"%PDF-"):
        raise ValueError("O arquivo não possui assinatura PDF válida.")

    try:
        reader = PdfReader(BytesIO(raw), strict=True)
        if reader.is_encrypted:
            raise ValueError("PDF protegido por senha não é aceito.")
        if len(reader.pages) == 0:
            raise ValueError("O PDF não contém páginas.")
        if len(reader.pages) > MAX_PDF_PAGES:
            raise ValueError("O PDF excede o limite de 30 páginas.")

        pages: list[str] = []
        total_characters = 0
        for page in reader.pages:
            text = page.extract_text() or ""
            total_characters += len(text)
            if total_characters > MAX_EXTRACTED_CHARACTERS:
                raise ValueError("O texto extraído do PDF excede o limite permitido.")
            pages.append(text)
    except ValueError:
        raise
    except (PdfReadError, KeyError, OSError, TypeError, ZeroDivisionError):
        raise ValueError("Não foi possível interpretar o PDF.") from None

    if not any(page.strip() for page in pages):
        raise ValueError(
            "O PDF não contém texto selecionável. Extratos digitalizados exigem OCR e não são aceitos nesta versão."
        )
    return pages
