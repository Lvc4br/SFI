import hashlib
import json
import uuid

import pytest

from sfi_worker.pdf_sandbox import (
    PdfSandboxClient,
    SandboxProtocolError,
    validate_parser_result,
)


def valid_result():
    return {
        "schema_version": 1,
        "status": "review_required",
        "page_count": 2,
        "extracted_page_count": 2,
        "text": "statement",
        "text_char_count": 9,
        "truncated": False,
        "source_kind": "text_pdf",
    }


def test_valid_parser_result_is_review_only():
    result = validate_parser_result(json.dumps(valid_result()).encode())
    assert result.status == "review_required"
    assert result.text == "statement"
    assert result.page_count == 2


def test_rejected_parser_result_has_bounded_code():
    result = validate_parser_result(
        b'{"schema_version":1,"status":"rejected","error_code":"invalid_pdf_signature"}'
    )
    assert result.status == "rejected"
    assert result.error_code == "invalid_pdf_signature"


@pytest.mark.parametrize(
    "mutate",
    [
        lambda value: value.update(status="success"),
        lambda value: value.update(text_char_count=999),
        lambda value: value.update(page_count=True),
        lambda value: value.update(source_kind="image_pdf"),
        lambda value: value.update(unexpected="field"),
        lambda value: value.update(text="x" * 400_001),
    ],
)
def test_invalid_parser_fields_are_rejected(mutate):
    value = valid_result()
    mutate(value)
    with pytest.raises(SandboxProtocolError):
        validate_parser_result(json.dumps(value).encode())


def test_invalid_json_and_oversized_response_are_rejected():
    with pytest.raises(SandboxProtocolError):
        validate_parser_result(b"not-json")
    with pytest.raises(SandboxProtocolError):
        validate_parser_result(b" " * 2_000_001)


def test_client_requires_https_and_safe_endpoint():
    with pytest.raises(ValueError):
        PdfSandboxClient(endpoint_url="http://sandbox.local", bearer_token="secret")
    with pytest.raises(ValueError):
        PdfSandboxClient(endpoint_url="https://user:pass@sandbox.local", bearer_token="secret")
    with pytest.raises(ValueError):
        PdfSandboxClient(endpoint_url="https://sandbox.local?token=x", bearer_token="secret")


@pytest.mark.asyncio
async def test_client_rejects_bad_input_before_transport():
    client = PdfSandboxClient(endpoint_url="https://sandbox.example", bearer_token="secret")
    with pytest.raises(ValueError):
        await client.parse(
            job_id=uuid.uuid4(),
            user_id=uuid.uuid4(),
            object_id=uuid.uuid4(),
            content=b"not a pdf",
            sha256="0" * 64,
        )



@pytest.mark.asyncio
async def test_client_rejects_checksum_mismatch_before_transport():
    client = PdfSandboxClient(endpoint_url="https://sandbox.example", bearer_token="secret")
    content = b"%PDF-1.7\nbody"
    with pytest.raises(ValueError, match="checksum"):
        await client.parse(
            job_id=uuid.uuid4(),
            user_id=uuid.uuid4(),
            object_id=uuid.uuid4(),
            content=content,
            sha256="0" * 64,
        )
