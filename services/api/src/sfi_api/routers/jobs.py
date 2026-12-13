import asyncio
import hashlib
import logging
import re
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import boto3
from botocore.config import Config as BotoConfig
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from sfi_api.config import get_settings
from sfi_api.database import get_session
from sfi_api.dependencies import get_current_user
from sfi_api.models.bank_reconciliation import BankStatementEntry, BankStatementImport
from sfi_api.models.finance import Account
from sfi_api.models.pdf_extraction_result import PdfExtractionResult
from sfi_api.models.private_object import PrivateObject
from sfi_api.models.user import User
from sfi_api.models.worker_job import WorkerJob
from sfi_api.pdf_statement_candidates import extract_pdf_statement_candidates
from sfi_api.schemas.bank_reconciliation import StatementImportResponse
from sfi_api.schemas.pdf_extraction_job import PdfExtractionJobSubmissionResponse
from sfi_api.schemas.pdf_statement_candidate import (
    PdfExtractionImportRequest,
    PdfStatementCandidate,
)
from sfi_api.schemas.pdf_extraction_result import (
    PdfExtractionReviewRequest,
    PdfExtractionResultResponse,
)
from sfi_api.schemas.worker_job import WorkerJobStatus
router = APIRouter(prefix="/jobs", tags=["jobs"])
logger = logging.getLogger(__name__)
PDF_UPLOAD_MAX_BYTES = 2 * 1024 * 1024
PDF_TASK_TYPE = "bank_statement.pdf.extract.v1"
PDF_MAX_IMPORT_CANDIDATES = 500


@router.get("", response_model=list[WorkerJobStatus])
async def list_jobs(
    offset: int = Query(default=0, ge=0, le=100_000),
    limit: int = Query(default=50, ge=1, le=100),
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[WorkerJobStatus]:
    jobs = await session.scalars(
        select(WorkerJob)
        .where(WorkerJob.user_id == user.id)
        .order_by(WorkerJob.created_at.desc(), WorkerJob.id.desc())
        .offset(offset)
        .limit(limit)
    )
    return [WorkerJobStatus.model_validate(job) for job in jobs.all()]


@router.get("/{job_id}", response_model=WorkerJobStatus)
async def get_job(
    job_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> WorkerJobStatus:
    job = await session.scalar(
        select(WorkerJob).where(
            WorkerJob.id == job_id,
            WorkerJob.user_id == user.id,
        )
    )
    if job is None:
        raise HTTPException(status_code=404, detail="Tarefa não encontrada.")
    return WorkerJobStatus.model_validate(job)



@router.get(
    "/{job_id}/pdf-extraction",
    response_model=PdfExtractionResultResponse,
)
async def get_pdf_extraction_result(
    job_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> PdfExtractionResultResponse:
    result = await session.scalar(
        select(PdfExtractionResult).where(
            PdfExtractionResult.job_id == job_id,
            PdfExtractionResult.user_id == user.id,
        )
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Resultado de extração não encontrado.")
    return PdfExtractionResultResponse.model_validate(result)


@router.post(
    "/{job_id}/pdf-extraction/review",
    response_model=PdfExtractionResultResponse,
)
async def review_pdf_extraction_result(
    job_id: uuid.UUID,
    payload: PdfExtractionReviewRequest,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> PdfExtractionResultResponse:
    result = await session.scalar(
        select(PdfExtractionResult).where(
            PdfExtractionResult.job_id == job_id,
            PdfExtractionResult.user_id == user.id,
        )
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Resultado de extração não encontrado.")
    if result.status != "pending_review":
        raise HTTPException(status_code=409, detail="Este resultado já foi revisado.")

    reviewed_at = datetime.now(UTC)
    updated = await session.execute(
        update(PdfExtractionResult)
        .where(
            PdfExtractionResult.id == result.id,
            PdfExtractionResult.user_id == user.id,
            PdfExtractionResult.status == "pending_review",
        )
        .values(status=payload.decision, reviewed_at=reviewed_at)
    )
    if updated.rowcount != 1:
        await session.rollback()
        raise HTTPException(status_code=409, detail="O resultado foi revisado em outra sessão.")
    await session.commit()
    await session.refresh(result)
    return PdfExtractionResultResponse.model_validate(result)


@router.post(
    "/pdf-extractions",
    response_model=PdfExtractionJobSubmissionResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def submit_pdf_extraction(
    request: Request,
    response: Response,
    idempotency_key: str = Header(
        ..., alias="Idempotency-Key", min_length=1, max_length=128
    ),
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> PdfExtractionJobSubmissionResponse:
    settings = get_settings()
    storage_values = (
        settings.storage_endpoint_url,
        settings.storage_bucket,
        settings.storage_access_key_id,
        settings.storage_secret_access_key,
    )
    if not all(storage_values):
        raise HTTPException(status_code=503, detail="Armazenamento privado não configurado.")

    normalized_key = idempotency_key.strip()
    if not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", normalized_key):
        raise HTTPException(status_code=422, detail="Idempotency-Key inválida.")
    max_upload_bytes = min(PDF_UPLOAD_MAX_BYTES, settings.storage_max_file_bytes)
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type != "application/pdf":
        raise HTTPException(status_code=415, detail="Envie o arquivo com Content-Type application/pdf.")

    declared_length = request.headers.get("content-length")
    if declared_length and declared_length.isdigit() and int(declared_length) > max_upload_bytes:
        raise HTTPException(status_code=413, detail="O PDF deve ter até 2 MiB.")

    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > max_upload_bytes:
            raise HTTPException(status_code=413, detail="O PDF deve ter até 2 MiB.")
        body.extend(chunk)
    content = bytes(body)
    if len(content) < 8 or not content.startswith(b"%PDF-"):
        raise HTTPException(status_code=415, detail="O arquivo não possui uma assinatura PDF válida.")

    digest = hashlib.sha256(content).hexdigest()
    existing = await session.scalar(
        select(WorkerJob).where(
            WorkerJob.user_id == user.id,
            WorkerJob.idempotency_key == normalized_key,
        )
    )
    if existing is not None:
        if existing.request_hash != digest:
            raise HTTPException(status_code=409, detail="Idempotency-Key já utilizada com outro arquivo.")
        response.status_code = status.HTTP_200_OK
        return PdfExtractionJobSubmissionResponse.model_validate(existing)

    object_id = uuid.uuid4()
    object_key = f"users/{user.id.hex}/{object_id.hex}"
    job = WorkerJob(
        user_id=user.id,
        task_type=PDF_TASK_TYPE,
        payload={"private_object_id": str(object_id)},
        idempotency_key=normalized_key,
        request_hash=digest,
        max_attempts=5,
    )
    private_object = PrivateObject(
        id=object_id,
        user_id=user.id,
        object_key=object_key,
        sha256=digest,
        size_bytes=len(content),
        content_type="application/pdf",
        expires_at=datetime.now(UTC) + timedelta(days=30),
    )

    storage = boto3.client(
        "s3",
        config=BotoConfig(
            connect_timeout=5,
            read_timeout=20,
            retries={"max_attempts": 2, "mode": "standard"},
        ),
        endpoint_url=settings.storage_endpoint_url,
        region_name=settings.storage_region,
        aws_access_key_id=settings.storage_access_key_id,
        aws_secret_access_key=settings.storage_secret_access_key,
    )
    try:
        await asyncio.to_thread(
            storage.put_object,
            Bucket=settings.storage_bucket,
            Key=object_key,
            Body=content,
            ContentType="application/pdf",
            ServerSideEncryption="AES256",
            Metadata={"sha256": digest},
        )
    except Exception:
        raise HTTPException(status_code=503, detail="Não foi possível armazenar o PDF com segurança.") from None

    session.add(private_object)
    session.add(job)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        try:
            await asyncio.to_thread(
                storage.delete_object,
                Bucket=settings.storage_bucket,
                Key=object_key,
            )
        except Exception:
            logger.error("pdf_upload_orphan_cleanup_failed object_id=%s", object_id)
        existing = await session.scalar(
            select(WorkerJob).where(
                WorkerJob.user_id == user.id,
                WorkerJob.idempotency_key == normalized_key,
            )
        )
        if existing is not None and existing.request_hash == digest:
            response.status_code = status.HTTP_200_OK
            return PdfExtractionJobSubmissionResponse.model_validate(existing)
        if existing is not None:
            raise HTTPException(status_code=409, detail="Idempotency-Key já utilizada com outro arquivo.") from None
        raise HTTPException(status_code=503, detail="Não foi possível registrar a tarefa de extração.") from None
    except Exception:
        await session.rollback()
        # Commit outcome may be ambiguous after a network failure. Keep the object rather
        # than risk deleting a file referenced by a committed job; an orphan sweeper is required.
        logger.error("pdf_upload_commit_outcome_uncertain object_id=%s", object_id)
        raise HTTPException(status_code=503, detail="Não foi possível confirmar a tarefa de extração.") from None

    return PdfExtractionJobSubmissionResponse.model_validate(job)


def _pdf_candidate_fingerprint(
    account_id: uuid.UUID,
    occurred_at: datetime,
    description: str,
    transaction_type: str,
    amount: Decimal,
) -> str:
    identity = "|".join((
        occurred_at.isoformat(),
        " ".join(description.casefold().split()),
        transaction_type,
        format(amount, ".2f"),
    ))
    return hashlib.sha256(f"{account_id}:{identity}".encode()).hexdigest()


async def _accepted_pdf_result(
    session: AsyncSession,
    *,
    job_id: uuid.UUID,
    user_id: uuid.UUID,
) -> PdfExtractionResult:
    job = await session.scalar(
        select(WorkerJob).where(
            WorkerJob.id == job_id,
            WorkerJob.user_id == user_id,
            WorkerJob.task_type == PDF_TASK_TYPE,
        )
    )
    if job is None:
        raise HTTPException(status_code=404, detail="Tarefa PDF não encontrada.")
    result = await session.scalar(
        select(PdfExtractionResult).where(
            PdfExtractionResult.job_id == job_id,
            PdfExtractionResult.user_id == user_id,
        )
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Resultado de extração não encontrado.")
    if job.status != "succeeded":
        raise HTTPException(status_code=409, detail="O processamento PDF ainda não foi concluído.")
    if result.status != "accepted":
        raise HTTPException(
            status_code=409,
            detail="Revise e aceite o texto extraído antes de gerar candidatos.",
        )
    return result


def _pdf_candidates_for_user(
    result: PdfExtractionResult,
    job_id: uuid.UUID,
    timezone_name: str,
) -> list[dict]:
    try:
        timezone = ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, ValueError):
        raise HTTPException(status_code=422, detail="Fuso horário inválido.") from None
    try:
        return extract_pdf_statement_candidates(
            result.extracted_text,
            job_id=str(job_id),
            timezone=timezone,
            max_candidates=PDF_MAX_IMPORT_CANDIDATES,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.get(
    "/{job_id}/pdf-extraction/candidates",
    response_model=list[PdfStatementCandidate],
)
async def preview_pdf_statement_candidates(
    job_id: uuid.UUID,
    request: Request,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[PdfStatementCandidate]:
    result = await _accepted_pdf_result(session, job_id=job_id, user_id=user.id)
    timezone_name = request.headers.get("X-Timezone", "UTC")
    candidates = _pdf_candidates_for_user(result, job_id, timezone_name)
    return [PdfStatementCandidate.model_validate(candidate) for candidate in candidates]


@router.post(
    "/{job_id}/pdf-extraction/import",
    response_model=StatementImportResponse,
    status_code=status.HTTP_201_CREATED,
)
async def import_accepted_pdf_candidates(
    job_id: uuid.UUID,
    payload: PdfExtractionImportRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> StatementImportResponse:
    result = await _accepted_pdf_result(session, job_id=job_id, user_id=user.id)
    account = await session.scalar(
        select(Account).where(
            Account.id == payload.account_id,
            Account.user_id == user.id,
        )
    )
    if account is None:
        raise HTTPException(status_code=404, detail="Conta não encontrada.")
    if account.account_type == "credit":
        raise HTTPException(
            status_code=422,
            detail="Conciliação de cartões deve usar a área de faturas.",
        )

    if len(set(payload.candidate_ids)) != len(payload.candidate_ids):
        raise HTTPException(status_code=422, detail="A seleção contém candidatos duplicados.")
    timezone_name = request.headers.get("X-Timezone", "UTC")
    candidates = _pdf_candidates_for_user(result, job_id, timezone_name)
    by_id = {candidate["candidate_id"]: candidate for candidate in candidates}
    if any(candidate_id not in by_id for candidate_id in payload.candidate_ids):
        raise HTTPException(status_code=422, detail="A seleção contém candidatos inválidos ou desatualizados.")
    selected_candidates = [by_id[candidate_id] for candidate_id in payload.candidate_ids]

    existing_import = await session.scalar(
        select(BankStatementImport).where(
            BankStatementImport.user_id == user.id,
            BankStatementImport.account_id == account.id,
            BankStatementImport.file_sha256 == result.content_sha256,
        )
    )
    if existing_import is not None:
        response.status_code = status.HTTP_200_OK
        return StatementImportResponse(
            import_id=existing_import.id,
            rows_processed=existing_import.row_count,
            created=0,
            skipped=existing_import.row_count,
        )

    statement_import = BankStatementImport(
        user_id=user.id,
        account_id=account.id,
        file_name=f"Extrato PDF {job_id}.pdf",
        file_sha256=result.content_sha256,
        row_count=len(selected_candidates),
    )
    session.add(statement_import)

    try:
        await session.flush()
        prepared: list[dict] = []
        seen: set[str] = set()
        for candidate in selected_candidates:
            fingerprint = _pdf_candidate_fingerprint(
                account.id,
                candidate["occurred_at"],
                candidate["description"],
                candidate["transaction_type"],
                candidate["amount"],
            )
            if fingerprint in seen:
                continue
            seen.add(fingerprint)
            prepared.append({**candidate, "fingerprint": fingerprint})

        existing_fingerprints = set(
            (
                await session.scalars(
                    select(BankStatementEntry.fingerprint).where(
                        BankStatementEntry.user_id == user.id,
                        BankStatementEntry.account_id == account.id,
                        BankStatementEntry.fingerprint.in_(
                            [item["fingerprint"] for item in prepared]
                        ),
                    )
                )
            ).all()
        ) if prepared else set()

        created = 0
        skipped = 0
        for item in prepared:
            if item["fingerprint"] in existing_fingerprints:
                skipped += 1
                continue
            session.add(
                BankStatementEntry(
                    user_id=user.id,
                    import_id=statement_import.id,
                    account_id=account.id,
                    external_id=None,
                    fingerprint=item["fingerprint"],
                    occurred_at=item["occurred_at"],
                    description=item["description"],
                    transaction_type=item["transaction_type"],
                    amount=item["amount"],
                )
            )
            created += 1
        skipped += len(selected_candidates) - len(prepared)
        await session.commit()
    except IntegrityError:
        await session.rollback()
        existing_import = await session.scalar(
            select(BankStatementImport).where(
                BankStatementImport.user_id == user.id,
                BankStatementImport.account_id == account.id,
                BankStatementImport.file_sha256 == result.content_sha256,
            )
        )
        if existing_import is not None:
            response.status_code = status.HTTP_200_OK
            return StatementImportResponse(
                import_id=existing_import.id,
                rows_processed=existing_import.row_count,
                created=0,
                skipped=existing_import.row_count,
            )
        raise HTTPException(
            status_code=409,
            detail="A importação encontrou uma alteração concorrente. Atualize a conciliação.",
        ) from None
    return StatementImportResponse(
        import_id=statement_import.id,
        rows_processed=len(selected_candidates),
        created=created,
        skipped=skipped,
    )
