from pathlib import Path

import pytest
from pypdf import PdfWriter

from parser import ParserInputError, extract_pdf


def make_pdf(path: Path, pages: int = 1) -> Path:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=72, height=72)
    with path.open("wb") as stream:
        writer.write(stream)
    return path


def test_extract_pdf_returns_review_only_result(tmp_path):
    path = make_pdf(tmp_path / "empty-text.pdf")

    result = extract_pdf(path)

    assert result["status"] == "review_required"
    assert result["schema_version"] == 1
    assert result["page_count"] == 1
    assert result["text"] == ""
    assert result["source_kind"] == "text_pdf"


def test_rejects_pdf_over_page_limit(tmp_path, monkeypatch):
    path = make_pdf(tmp_path / "many-pages.pdf", pages=2)
    monkeypatch.setattr("parser.MAX_PAGES", 1)

    with pytest.raises(ParserInputError, match="page_count_out_of_range"):
        extract_pdf(path)


def test_rejects_non_pdf(tmp_path):
    path = tmp_path / "not-pdf.bin"
    path.write_bytes(b"not a pdf document")

    with pytest.raises(ParserInputError, match="invalid_pdf_signature"):
        extract_pdf(path)


def test_rejects_input_above_size_limit(tmp_path, monkeypatch):
    path = make_pdf(tmp_path / "too-large.pdf")
    monkeypatch.setattr("parser.MAX_INPUT_BYTES", path.stat().st_size - 1)

    with pytest.raises(ParserInputError, match="input_size_out_of_range"):
        extract_pdf(path)


def test_extract_pdf_removes_invalid_unicode_surrogates(tmp_path, monkeypatch):
    path = make_pdf(tmp_path / "unicode.pdf")

    class FakePage:
        def extract_text(self):
            return "A\\ud800B"

    class FakeReader:
        is_encrypted = False

        def __init__(self):
            self.pages = [FakePage()]

    monkeypatch.setattr("parser.PdfReader", lambda *_args, **_kwargs: FakeReader())

    result = extract_pdf(path)

    assert result["text"] == "AB"
    assert result["text_char_count"] == 2
