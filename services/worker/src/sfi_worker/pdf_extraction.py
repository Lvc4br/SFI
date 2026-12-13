import json
import uuid

import asyncpg

from sfi_worker.config import WorkerSettings
from sfi_worker.errors import PermanentJobError
from sfi_worker.pdf_sandbox import (
    PdfSandboxClient,
    SandboxProtocolError,
    SandboxUnavailableError,
)
from sfi_worker.private_objects import (
    PrivateObjectIntegrityError,
    PrivateObjectReader,
    PrivateObjectUnavailableError,
)
from sfi_worker.queue import ClaimedJob
from sfi_worker.registry import register_handler

PDF_TASK_TYPE = "bank_statement.pdf.extract.v1"
PARSER_VERSION = "sfi-pdf-text-v1"


def build_pdf_extraction_handler(
    pool: asyncpg.Pool,
    settings: WorkerSettings,
):
    if not settings.pdf_sandbox_endpoint_url or not settings.pdf_sandbox_bearer_token:
        raise ValueError("PDF sandbox não configurado.")
    if not all(
        (
            settings.storage_endpoint_url,
            settings.storage_bucket,
            settings.storage_access_key_id,
            settings.storage_secret_access_key,
        )
    ):
        raise ValueError("Storage privado não configurado.")

    reader = PrivateObjectReader(pool, settings)
    sandbox = PdfSandboxClient(
        endpoint_url=settings.pdf_sandbox_endpoint_url,
        bearer_token=settings.pdf_sandbox_bearer_token,
        timeout_seconds=settings.pdf_sandbox_timeout_seconds,
    )

    async def handle(job: ClaimedJob) -> None:
        try:
            object_id = uuid.UUID(str(job.payload["private_object_id"]))
            user_id = uuid.UUID(str(job.user_id))
        except (KeyError, TypeError, ValueError):
            raise PermanentJobError("pdf_job_payload_invalid") from None

        try:
            private_object = await reader.read_for_job(
                job_id=uuid.UUID(str(job.id)),
                user_id=user_id,
                object_id=object_id,
                lease_token=job.lease_token,
            )
        except PrivateObjectUnavailableError:
            raise PermanentJobError("pdf_object_unavailable") from None
        except PrivateObjectIntegrityError:
            raise PermanentJobError("pdf_object_integrity_failed") from None

        try:
            parsed = await sandbox.parse(
                job_id=uuid.UUID(str(job.id)),
                user_id=user_id,
                object_id=object_id,
                content=private_object.content,
                sha256=private_object.sha256,
            )
        except SandboxProtocolError:
            raise PermanentJobError("pdf_sandbox_protocol_invalid") from None
        except SandboxUnavailableError:
            raise

        if parsed.status == "rejected":
            code = parsed.error_code or "pdf_rejected"
            if not code.replace("_", "").isalnum() or len(code) > 80:
                code = "pdf_rejected"
            raise PermanentJobError(code)

        if (
            parsed.status != "review_required"
            or parsed.text is None
            or parsed.page_count is None
            or parsed.text_char_count != len(parsed.text)
        ):
            raise PermanentJobError("pdf_sandbox_result_invalid")

        parser_metadata = {
            "schema_version": 1,
            "source_kind": parsed.source_kind,
            "extracted_page_count": parsed.extracted_page_count,
            "truncated": parsed.truncated,
        }
        async with pool.acquire() as connection:
            await connection.fetchval(
                """
                INSERT INTO pdf_extraction_results (
                    id, job_id, user_id, private_object_id, lease_token,
                    extracted_text, char_count, page_count, content_sha256,
                    parser_version, parser_metadata, status
                )
                SELECT
                    $1, job.id, job.user_id, $4, job.lease_token,
                    $5, $6, $7, $8, $9, $10::jsonb, 'pending_review'
                FROM worker_jobs AS job
                WHERE job.id = $2
                  AND job.user_id = $3
                  AND job.status = 'processing'
                  AND job.locked_until > now()
                  AND job.lease_token = $11
                  AND job.payload ->> 'private_object_id' = $4::text
                ON CONFLICT (job_id) DO NOTHING
                RETURNING id
                """,
                uuid.uuid4(),
                uuid.UUID(str(job.id)),
                user_id,
                object_id,
                parsed.text,
                parsed.text_char_count,
                parsed.page_count,
                private_object.sha256,
                PARSER_VERSION,
                json.dumps(parser_metadata, separators=(",", ":")),
                job.lease_token,
            )

    return handle


def register_pdf_extraction_handler(
    pool: asyncpg.Pool,
    settings: WorkerSettings,
) -> bool:
    if not (
        settings.pdf_sandbox_endpoint_url
        and settings.pdf_sandbox_bearer_token
        and settings.storage_endpoint_url
        and settings.storage_bucket
        and settings.storage_access_key_id
        and settings.storage_secret_access_key
    ):
        return False
    register_handler(PDF_TASK_TYPE, build_pdf_extraction_handler(pool, settings))
    return True
