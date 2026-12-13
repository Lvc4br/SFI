"""Authenticated client for the dedicated, isolated PDF sandbox service.

The worker never launches containers or exposes its Docker socket. The sandbox
service owns the runtime boundary and receives only one bounded PDF plus
non-secret correlation metadata.
"""

import asyncio
import hashlib
import json
import urllib.request
import uuid
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit


MAX_SANDBOX_RESPONSE_BYTES = 2_000_000
MAX_EXTRACTED_TEXT_CHARS = 400_000
MAX_PAGES = 500


class SandboxUnavailableError(RuntimeError):
    """The dedicated sandbox service could not process the request."""


class SandboxProtocolError(RuntimeError):
    """The sandbox response violates the versioned parser contract."""


@dataclass(frozen=True, slots=True)
class PdfParseResult:
    status: str
    page_count: int | None = None
    extracted_page_count: int | None = None
    text: str | None = None
    text_char_count: int | None = None
    truncated: bool | None = None
    source_kind: str | None = None
    error_code: str | None = None


def validate_parser_result(raw: bytes) -> PdfParseResult:
    if not raw or len(raw) > MAX_SANDBOX_RESPONSE_BYTES:
        raise SandboxProtocolError("sandbox_response_size_invalid")
    try:
        value = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SandboxProtocolError("sandbox_response_invalid_json") from exc
    if (
        not isinstance(value, dict)
        or isinstance(value.get("schema_version"), bool)
        or not isinstance(value.get("schema_version"), int)
        or value["schema_version"] != 1
    ):
        raise SandboxProtocolError("sandbox_schema_version_unsupported")

    status = value.get("status")
    if status == "rejected":
        if set(value) != {"schema_version", "status", "error_code"}:
            raise SandboxProtocolError("sandbox_rejection_schema_invalid")
        code = value.get("error_code")
        if not isinstance(code, str) or not code or len(code) > 80 or not code.replace("_", "").isalnum():
            raise SandboxProtocolError("sandbox_error_code_invalid")
        return PdfParseResult(status="rejected", error_code=code)

    expected = {
        "schema_version", "status", "page_count", "extracted_page_count",
        "text", "text_char_count", "truncated", "source_kind",
    }
    if status != "review_required" or set(value) != expected:
        raise SandboxProtocolError("sandbox_result_schema_invalid")

    page_count = value["page_count"]
    extracted_page_count = value["extracted_page_count"]
    text = value["text"]
    text_char_count = value["text_char_count"]
    truncated = value["truncated"]
    try:
        text_byte_count = len(text.encode("utf-8")) if isinstance(text, str) else -1
    except UnicodeEncodeError:
        raise SandboxProtocolError("sandbox_text_encoding_invalid") from None
    if (
        isinstance(page_count, bool) or not isinstance(page_count, int)
        or not 1 <= page_count <= MAX_PAGES
        or isinstance(extracted_page_count, bool) or not isinstance(extracted_page_count, int)
        or not 0 <= extracted_page_count <= page_count
        or not isinstance(text, str) or len(text) > MAX_EXTRACTED_TEXT_CHARS
        or text_byte_count > 1_600_000
        or isinstance(text_char_count, bool) or not isinstance(text_char_count, int)
        or text_char_count != len(text)
        or not isinstance(truncated, bool)
        or value["source_kind"] != "text_pdf"
    ):
        raise SandboxProtocolError("sandbox_result_fields_invalid")
    return PdfParseResult(
        status="review_required",
        page_count=page_count,
        extracted_page_count=extracted_page_count,
        text=text,
        text_char_count=text_char_count,
        truncated=truncated,
        source_kind="text_pdf",
    )


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class PdfSandboxClient:
    """Call a separately deployed sandbox over authenticated HTTPS."""

    def __init__(
        self,
        *,
        endpoint_url: str,
        bearer_token: str,
        timeout_seconds: float = 35,
        opener: Any | None = None,
    ):
        parsed = urlsplit(endpoint_url)
        if (
            parsed.scheme != "https" or not parsed.netloc
            or parsed.username or parsed.password or parsed.query or parsed.fragment
        ):
            raise ValueError("PDF sandbox endpoint must be an HTTPS URL without credentials/query.")
        if not bearer_token or len(bearer_token) > 4096:
            raise ValueError("PDF sandbox bearer token is missing or invalid.")
        if not 1 <= timeout_seconds <= 60:
            raise ValueError("PDF sandbox timeout must be between 1 and 60 seconds.")
        self.endpoint_url = endpoint_url.rstrip("/") + "/v1/parse/pdf"
        self.bearer_token = bearer_token
        self.timeout_seconds = timeout_seconds
        self.opener = opener or urllib.request.build_opener(_NoRedirect())

    async def parse(
        self,
        *,
        job_id: uuid.UUID,
        user_id: uuid.UUID,
        object_id: uuid.UUID,
        content: bytes,
        sha256: str,
    ) -> PdfParseResult:
        if not content or len(content) > 20 * 1024 * 1024 or not content.startswith(b"%PDF-"):
            raise ValueError("PDF input is empty, oversized, or has an invalid signature.")
        if len(sha256) != 64 or any(char not in "0123456789abcdef" for char in sha256):
            raise ValueError("PDF checksum is invalid.")
        if hashlib.sha256(content).hexdigest() != sha256:
            raise ValueError("PDF checksum does not match the supplied content.")
        return await asyncio.to_thread(
            self._post,
            job_id=job_id,
            user_id=user_id,
            object_id=object_id,
            content=content,
            sha256=sha256,
        )

    def _post(self, *, job_id, user_id, object_id, content, sha256) -> PdfParseResult:
        boundary = "sfi-" + uuid.uuid4().hex
        metadata = json.dumps(
            {
                "schema_version": 1,
                "job_id": str(job_id),
                "user_id": str(user_id),
                "private_object_id": str(object_id),
                "sha256": sha256,
            },
            separators=(",", ":"),
        ).encode("utf-8")
        body = b"".join(
            [
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"metadata\"\r\nContent-Type: application/json\r\n\r\n".encode(),
                metadata,
                b"\r\n",
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"statement.pdf\"\r\nContent-Type: application/pdf\r\n\r\n".encode(),
                content,
                b"\r\n",
                f"--{boundary}--\r\n".encode(),
            ]
        )
        request = urllib.request.Request(
            self.endpoint_url,
            data=body,
            headers={
                "Authorization": f"Bearer {self.bearer_token}",
                "Content-Type": f"multipart/form-data; boundary={boundary}",
                "Accept": "application/json",
                "User-Agent": "SFI-worker/1",
            },
            method="POST",
        )
        try:
            with self.opener.open(request, timeout=self.timeout_seconds) as response:
                if response.status != 200:
                    raise SandboxUnavailableError("sandbox_http_status_invalid")
                raw = response.read(MAX_SANDBOX_RESPONSE_BYTES + 1)
        except HTTPError as exc:
            # Do not include response body, headers, URL or credentials in logs/errors.
            raise SandboxUnavailableError(f"sandbox_http_{exc.code}") from None
        except (URLError, TimeoutError, OSError) as exc:
            raise SandboxUnavailableError("sandbox_transport_failed") from exc
        return validate_parser_result(raw)
