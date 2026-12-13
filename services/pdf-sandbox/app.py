"""Authenticated, isolated PDF parser runner.

This service is the only component allowed to invoke the dedicated Docker
engine. Deploy it on a disposable sandbox host with no application secrets.
"""
import asyncio
import hashlib
import hmac
import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Literal
from uuid import UUID

from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ValidationError

MAX_INPUT_BYTES = 20 * 1024 * 1024
MAX_OUTPUT_BYTES = 1_900_000
MAX_TEXT_CHARS = 400_000
MAX_PAGES = 500
PARSER_TIMEOUT_SECONDS = 30
MAX_CONCURRENT_PARSERS = 2
IMAGE_DIGEST_PATTERN = re.compile(r"^.+@sha256:[0-9a-f]{64}$")
ERROR_CODE_PATTERN = re.compile(r"^[a-zA-Z0-9_]{1,80}$")

app = FastAPI(
    title="SFI PDF Sandbox",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
_parser_slots = asyncio.Semaphore(MAX_CONCURRENT_PARSERS)


class ParseMetadata(BaseModel):
    schema_version: Literal[1]
    job_id: UUID
    user_id: UUID
    private_object_id: UUID
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


def _configuration() -> tuple[str, str]:
    token = os.environ.get("SFI_PDF_SANDBOX_TOKEN", "")
    image = os.environ.get("SFI_PDF_PARSER_IMAGE", "")
    if len(token) < 32 or len(token) > 4096:
        raise HTTPException(status_code=503, detail="sandbox_not_configured")
    if not IMAGE_DIGEST_PATTERN.fullmatch(image):
        raise HTTPException(status_code=503, detail="parser_image_not_pinned")
    if shutil.which("docker") is None:
        raise HTTPException(status_code=503, detail="sandbox_runtime_unavailable")
    return token, image


def _authorized(header: str | None, expected: str) -> bool:
    if not header or not header.startswith("Bearer "):
        return False
    supplied = header[7:]
    return bool(supplied) and hmac.compare_digest(supplied, expected)


def _validate_parser_output(raw: bytes) -> dict:
    if not raw or len(raw) > MAX_OUTPUT_BYTES:
        raise HTTPException(status_code=502, detail="parser_output_size_invalid")
    try:
        value = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise HTTPException(status_code=502, detail="parser_output_invalid_json") from None
    if not isinstance(value, dict) or value.get("schema_version") != 1:
        raise HTTPException(status_code=502, detail="parser_schema_version_invalid")

    if value.get("status") == "rejected":
        if set(value) != {"schema_version", "status", "error_code"}:
            raise HTTPException(status_code=502, detail="parser_rejection_schema_invalid")
        if not isinstance(value["error_code"], str) or not ERROR_CODE_PATTERN.fullmatch(value["error_code"]):
            raise HTTPException(status_code=502, detail="parser_error_code_invalid")
        return value

    expected_keys = {
        "schema_version",
        "status",
        "page_count",
        "extracted_page_count",
        "text",
        "text_char_count",
        "truncated",
        "source_kind",
    }
    if set(value) != expected_keys or value.get("status") != "review_required":
        raise HTTPException(status_code=502, detail="parser_result_schema_invalid")

    page_count = value["page_count"]
    extracted_pages = value["extracted_page_count"]
    text = value["text"]
    text_char_count = value["text_char_count"]
    if (
        isinstance(page_count, bool)
        or not isinstance(page_count, int)
        or not 1 <= page_count <= MAX_PAGES
        or isinstance(extracted_pages, bool)
        or not isinstance(extracted_pages, int)
        or not 0 <= extracted_pages <= page_count
        or not isinstance(text, str)
        or len(text) > MAX_TEXT_CHARS
        or len(text.encode("utf-8")) > 1_600_000
        or isinstance(text_char_count, bool)
        or not isinstance(text_char_count, int)
        or text_char_count != len(text)
        or not isinstance(value["truncated"], bool)
        or value["source_kind"] != "text_pdf"
    ):
        raise HTTPException(status_code=502, detail="parser_result_fields_invalid")
    return value


async def _run_parser(content: bytes, image: str) -> bytes:
    async with _parser_slots:
        with tempfile.TemporaryDirectory(prefix="sfi-pdf-") as temporary:
            directory = Path(temporary)
            directory.chmod(0o755)
            input_path = directory / "statement.pdf"
            input_path.write_bytes(content)
            input_path.chmod(0o444)

            command = [
                "docker", "run", "--rm", "--pull=never",
                "--network=none", "--read-only",
                "--memory=256m", "--memory-swap=256m", "--cpus=1.0",
                "--pids-limit=32", "--cap-drop=ALL",
                "--security-opt=no-new-privileges",
                "--user=65532:65532",
                "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=16m",
                "--mount",
                f"type=bind,source={input_path},target=/input/statement.pdf,readonly",
                image,
            ]
            process = await asyncio.create_subprocess_exec(
                *command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
            )
            try:
                async with asyncio.timeout(PARSER_TIMEOUT_SECONDS):
                    output = await process.stdout.read(MAX_OUTPUT_BYTES + 1)
                    if len(output) > MAX_OUTPUT_BYTES:
                        process.kill()
                        await process.wait()
                        raise HTTPException(status_code=502, detail="parser_output_too_large")
                    return_code = await process.wait()
            except TimeoutError:
                process.kill()
                await process.wait()
                raise HTTPException(status_code=504, detail="parser_timeout") from None
            except BaseException:
                if process.returncode is None:
                    process.kill()
                    await process.wait()
                raise

            if return_code not in {0, 2}:
                raise HTTPException(status_code=503, detail="parser_runtime_failed")
            return output


@app.get("/healthz")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/v1/parse/pdf")
async def parse_pdf(
    metadata: str = Form(...),
    file: UploadFile = File(...),
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> JSONResponse:
    token, image = _configuration()
    if not _authorized(authorization, token):
        raise HTTPException(status_code=401, detail="unauthorized")

    try:
        parsed_metadata = ParseMetadata.model_validate_json(metadata)
    except ValidationError:
        raise HTTPException(status_code=422, detail="metadata_invalid") from None

    if file.content_type != "application/pdf":
        raise HTTPException(status_code=415, detail="pdf_content_type_required")
    content = await file.read(MAX_INPUT_BYTES + 1)
    await file.close()
    if len(content) < 8 or len(content) > MAX_INPUT_BYTES:
        raise HTTPException(status_code=413, detail="pdf_size_invalid")
    if not content.startswith(b"%PDF-"):
        raise HTTPException(status_code=415, detail="pdf_signature_invalid")
    if not hmac.compare_digest(hashlib.sha256(content).hexdigest(), parsed_metadata.sha256):
        raise HTTPException(status_code=422, detail="pdf_checksum_mismatch")

    output = await _run_parser(content, image)
    return JSONResponse(content=_validate_parser_output(output))
