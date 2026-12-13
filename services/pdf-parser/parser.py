"""Bounded PDF text extraction entrypoint for the isolated parser container."""

import json
import sys
from pathlib import Path

from pypdf import PdfReader

MAX_INPUT_BYTES = 20 * 1024 * 1024
MAX_PAGES = 500
MAX_PAGE_CHARS = 20_000
MAX_TOTAL_CHARS = 400_000
INPUT_PATH = Path("/input/statement.pdf")
MAX_OUTPUT_BYTES = 1_900_000


class ParserInputError(Exception):
    """The PDF is invalid, unsupported, or exceeds parser limits."""


def extract_pdf(path: Path) -> dict[str, object]:
    size = path.stat().st_size
    if size < 8 or size > MAX_INPUT_BYTES:
        raise ParserInputError("input_size_out_of_range")

    with path.open("rb") as stream:
        if stream.read(5) != b"%PDF-":
            raise ParserInputError("invalid_pdf_signature")
        stream.seek(0)
        reader = PdfReader(stream, strict=True)
        if reader.is_encrypted:
            raise ParserInputError("encrypted_pdf_unsupported")
        page_count = len(reader.pages)
        if page_count < 1 or page_count > MAX_PAGES:
            raise ParserInputError("page_count_out_of_range")

        extracted: list[str] = []
        total_chars = 0
        truncated = False
        for page in reader.pages:
            page_text = page.extract_text() or ""
            page_text = "".join(
                char
                for char in page_text
                if char in "\n\t" or (ord(char) >= 32 and not 127 <= ord(char) <= 159 and not 0xD800 <= ord(char) <= 0xDFFF)
            )
            if len(page_text) > MAX_PAGE_CHARS:
                page_text = page_text[:MAX_PAGE_CHARS]
                truncated = True
            remaining = MAX_TOTAL_CHARS - total_chars
            if remaining <= 0:
                truncated = True
                break
            if len(page_text) > remaining:
                page_text = page_text[:remaining]
                truncated = True
            extracted.append(page_text)
            total_chars += len(page_text)
            if truncated and total_chars >= MAX_TOTAL_CHARS:
                break

    return {
        "schema_version": 1,
        "status": "review_required",
        "page_count": page_count,
        "extracted_page_count": len(extracted),
        "text": "\n\n".join(extracted),
        "text_char_count": total_chars,
        "truncated": truncated,
        "source_kind": "text_pdf",
    }


def main() -> int:
    try:
        result = extract_pdf(INPUT_PATH)
    except ParserInputError as exc:
        print(json.dumps({"schema_version": 1, "status": "rejected", "error_code": str(exc)}))
        return 2
    except Exception:  # noqa: BLE001
        # Never emit parser exception strings, paths, or document fragments.
        print(json.dumps({"schema_version": 1, "status": "rejected", "error_code": "pdf_parse_failed"}))
        return 2
    encoded = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
    if len(encoded.encode("utf-8")) > MAX_OUTPUT_BYTES:
        print(json.dumps({"schema_version": 1, "status": "rejected", "error_code": "parser_output_too_large"}))
        return 2
    print(encoded)
    return 0


if __name__ == "__main__":
    sys.exit(main())
