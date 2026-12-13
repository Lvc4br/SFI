"""Authenticated, isolated PDF parser runner.

This service is the only component allowed to invoke the dedicated Docker
engine. Deploy it on a disposable sandbox host with no application secrets.
"""
import asyncio
import hashlib
import hmac
import io
import json
import os
import re
import shutil
import tarfile
from typing import Annotated, Literal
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


@app.middleware("http")
async def enforce_upload_body_limit(request, call_next):
    if request.url.path == "/v1/parse/pdf" and request.method == "POST":
        raw_length = request.headers.get("content-length", "")
        if not raw_length.isdigit():
            return JSONResponse(status_code=411, content={"detail": "content_length_required"})
        if int(raw_length) > MAX_INPUT_BYTES + 64 * 1024:
            return JSONResponse(status_code=413, content={"detail": "request_body_too_large"})
    return await call_next(request)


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
    if (
        not isinstance(value, dict)
        or isinstance(value.get("schema_version"), bool)
        or not isinstance(value.get("schema_version"), int)
        or value["schema_version"] != 1
    ):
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
    try:
        text_byte_count = len(text.encode("utf-8")) if isinstance(text, str) else -1
    except UnicodeEncodeError:
        raise HTTPException(status_code=502, detail="parser_text_encoding_invalid") from None
    if (
        isinstance(page_count, bool)
        or not isinstance(page_count, int)
        or not 1 <= page_count <= MAX_PAGES
        or isinstance(extracted_pages, bool)
        or not isinstance(extracted_pages, int)
        or not 0 <= extracted_pages <= page_count
        or not isinstance(text, str)
        or len(text) > MAX_TEXT_CHARS
        or text_byte_count > 1_600_000
        or isinstance(text_char_count, bool)
        or not isinstance(text_char_count, int)
        or text_char_count != len(text)
        or not isinstance(value["truncated"], bool)
        or value["source_kind"] != "text_pdf"
    ):
        raise HTTPException(status_code=502, detail="parser_result_fields_invalid")
    return value


async def _run_command(*command: str, input_bytes: bytes | None = None, capture: bool = False):
    process = await asyncio.create_subprocess_exec(
        *command,
        stdin=asyncio.subprocess.PIPE if input_bytes is not None else asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE if capture else asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        async with asyncio.timeout(10):
            stdout, _ = await process.communicate(input_bytes)
    except TimeoutError:
        process.kill()
        await process.wait()
        raise HTTPException(status_code=504, detail="sandbox_runtime_timeout") from None
    if process.returncode != 0:
        raise HTTPException(status_code=503, detail="sandbox_runtime_failed")
    return stdout or b""


def _input_archive(content: bytes) -> bytes:
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w") as tar:
        entry = tarfile.TarInfo("statement.pdf")
        entry.size = len(content)
        entry.mode = 0o444
        tar.addfile(entry, io.BytesIO(content))
    return archive.getvalue()


async def _read_bounded(stream, maximum: int) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await stream.read(min(64 * 1024, maximum - total + 1))
        if not chunk:
            return b"".join(chunks)
        total += len(chunk)
        if total > maximum:
            raise HTTPException(status_code=502, detail="parser_output_too_large")
        chunks.append(chunk)


async def _run_parser(content: bytes, image: str) -> bytes:
    container_id = ""
    async with _parser_slots:
        create_command = [
            "docker", "create", "--pull=never",
            "--network=none", "--read-only",
            "--memory=256m", "--memory-swap=256m", "--cpus=1.0",
            "--pids-limit=32", "--cap-drop=ALL",
            "--ulimit", "nofile=64:64", "--ulimit", "fsize=2097152:2097152",
            "--ulimit", "core=0:0", "--shm-size=1m",
            "--security-opt=no-new-privileges",
            "--user=65532:65532",
            "--tmpfs", "/input:rw,noexec,nosuid,nodev,size=24m",
            "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=16m",
            "--entrypoint", "/bin/sh", image, "-c", "sleep 60",
        ]
        created = await _run_command(*create_command, capture=True)
        container_id = created.decode("ascii", errors="strict").strip()
        if not re.fullmatch(r"[0-9a-f]{12,64}", container_id):
            raise HTTPException(status_code=503, detail="sandbox_container_create_invalid")

        try:
            await _run_command("docker", "start", container_id)
            await _run_command(
                "docker", "cp", "-", f"{container_id}:/input",
                input_bytes=_input_archive(content),
            )
            process = await asyncio.create_subprocess_exec(
                "docker", "exec", container_id, "python", "-I", "/app/parser.py",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
            )
            try:
                async with asyncio.timeout(PARSER_TIMEOUT_SECONDS):
                    output = await _read_bounded(process.stdout, MAX_OUTPUT_BYTES)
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
        finally:
            try:
                await asyncio.wait_for(
                    _run_command("docker", "rm", "--force", container_id),
                    timeout=8,
                )
            except (OSError, HTTPException, TimeoutError):
                # The runtime must also have a host-side janitor for abandoned containers.
                pass


@app.get("/healthz")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/v1/parse/pdf")
async def parse_pdf(
    metadata: Annotated[str, Form(...)],
    file: Annotated[UploadFile, File(...)],
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
) -> JSONResponse:
    token, image = _configuration()
    if not _authorized(authorization, token):
        raise HTTPException(status_code=401, detail="unauthorized")

    if len(metadata) > 4096:
        raise HTTPException(status_code=413, detail="metadata_too_large")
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
