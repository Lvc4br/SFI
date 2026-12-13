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



class FakeResponse:
    status = 200

    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, _limit):
        return self.body


class FakeOpener:
    def __init__(self, body):
        self.body = body
        self.request = None
        self.timeout = None

    def open(self, request, timeout):
        self.request = request
        self.timeout = timeout
        return FakeResponse(self.body)


@pytest.mark.asyncio
async def test_client_sends_bounded_pdf_to_dedicated_endpoint():
    content = b"%PDF-1.7\nbody"
    opener = FakeOpener(json.dumps(valid_result()).encode())
    client = PdfSandboxClient(
        endpoint_url="https://sandbox.example.test/base",
        bearer_token="dedicated-token",
        timeout_seconds=22,
        opener=opener,
    )

    result = await client.parse(
        job_id=uuid.UUID("00000000-0000-0000-0000-000000000001"),
        user_id=uuid.UUID("00000000-0000-0000-0000-000000000002"),
        object_id=uuid.UUID("00000000-0000-0000-0000-000000000003"),
        content=content,
        sha256=hashlib.sha256(content).hexdigest(),
    )

    assert result.status == "review_required"
    assert opener.request.full_url == "https://sandbox.example.test/base/v1/parse/pdf"
    assert opener.request.get_header("Authorization") == "Bearer dedicated-token"
    assert opener.timeout == 22
    assert b"statement.pdf" in opener.request.data
    assert b"database_url" not in opener.request.data
    assert b"storage_secret_access_key" not in opener.request.data
    assert b"lease_token" not in opener.request.data


def test_parser_rejects_boolean_schema_version():
    value = valid_result()
    value["schema_version"] = True
    with pytest.raises(SandboxProtocolError):
        validate_parser_result(json.dumps(value).encode())


def test_parser_rejects_invalid_unicode_and_oversized_utf8_text():
    value = valid_result()
    value["text"] = "\\ud800"
    value["text_char_count"] = 1
    with pytest.raises(SandboxProtocolError):
        validate_parser_result(json.dumps(value).encode())

    value = valid_result()
    value["text"] = "🙂" * 400_000
    value["text_char_count"] = len(value["text"])
    result = validate_parser_result(json.dumps(value, ensure_ascii=False).encode())
    assert result.text_char_count == 400_000
