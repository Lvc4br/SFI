import hashlib
import logging
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from sfi_api.database import get_session
from sfi_api.dependencies import get_current_user
from sfi_api.models.private_object import PrivateObject
from sfi_api.models.user import User
from sfi_api.models.worker_job import WorkerJob
from sfi_api.schemas.worker_job import WorkerJobStatus
from sfi_api.storage import (
    InvalidStorageObjectError,
    PrivateObjectStorage,
    StorageNotConfiguredError,
)

router = APIRouter(prefix="/jobs", tags=["jobs"])
logger = logging.getLogger(__name__)
PDF_EXTRACTION_TASK = "bank_statement.pdf.extract.v1"


def get_private_storage() -> PrivateObjectStorage:
    return PrivateObjectStorage()


@router.post("", response_model=WorkerJobStatus, status_code=status.HTTP_202_ACCEPTED)
async def submit_pdf_job(
    request: Request,
    response: Response,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=1, max_length=128),
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> WorkerJobStatus:
    if idempotency_key.strip() != idempotency_key or any(ord(char) < 33 for char in idempotency_key):
        raise HTTPException(status_code=422, detail="Chave de idempotência inválida.")
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/pdf":
        raise HTTPException(status_code=415, detail="Envie o arquivo com Content-Type application/pdf.")

    storage = get_private_storage()
    if not request.headers.get("content-length"):
        # Streaming is bounded below even when the client omits Content-Length.
        pass
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            declared_length = int(content_length)
        except ValueError:
            raise HTTPException(status_code=400, detail="Content-Length inválido.") from None
        if declared_length <= 0 or declared_length > storage.max_bytes:
            raise HTTPException(status_code=413, detail="O PDF está vazio ou excede o limite permitido.")

    chunks: list[bytes] = []
    total_bytes = 0
    async for chunk in request.stream():
        total_bytes += len(chunk)
        if total_bytes > storage.max_bytes:
            raise HTTPException(status_code=413, detail="O PDF excede o limite permitido.")
        chunks.append(chunk)
    content = b"".join(chunks)
    if not content:
        raise HTTPException(status_code=422, detail="O PDF está vazio.")

    digest = hashlib.sha256(content).hexdigest()
    request_hash = hashlib.sha256(f"{PDF_EXTRACTION_TASK}:{digest}".encode()).hexdigest()
    existing = await session.scalar(
        select(WorkerJob).where(
            WorkerJob.user_id == user.id,
            WorkerJob.idempotency_key == idempotency_key,
        )
    )
    if existing is not None:
        if existing.request_hash != request_hash:
            raise HTTPException(status_code=409, detail="A chave de idempotência já foi usada com outro arquivo.")
        response.status_code = status.HTTP_200_OK
        return WorkerJobStatus.model_validate(existing)

    try:
        stored = await storage.put(
            user_id=user.id,
            content=content,
            content_type="application/pdf",
        )
    except StorageNotConfiguredError:
        raise HTTPException(status_code=503, detail="Armazenamento privado indisponível.") from None
    except InvalidStorageObjectError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None

    object_id = uuid.uuid4()
    job = WorkerJob(
        id=uuid.uuid4(),
        user_id=user.id,
        task_type=PDF_EXTRACTION_TASK,
        payload={
            "private_object_id": str(object_id),
            "object_key": stored.object_key,
            "sha256": stored.sha256,
        },
        idempotency_key=idempotency_key,
        request_hash=request_hash,
        status="queued",
        attempts=0,
        max_attempts=5,
    )
    session.add(
        PrivateObject(
            id=object_id,
            user_id=user.id,
            object_key=stored.object_key,
            sha256=stored.sha256,
            size_bytes=stored.size_bytes,
            content_type=stored.content_type,
        )
    )
    session.add(job)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        try:
            await storage.delete(object_key=stored.object_key, user_id=user.id)
        except Exception:
            logger.exception("Falha ao compensar objeto privado após conflito de idempotência.")
        existing = await session.scalar(
            select(WorkerJob).where(
                WorkerJob.user_id == user.id,
                WorkerJob.idempotency_key == idempotency_key,
            )
        )
        if existing is not None and existing.request_hash == request_hash:
            response.status_code = status.HTTP_200_OK
            return WorkerJobStatus.model_validate(existing)
        if existing is not None:
            raise HTTPException(status_code=409, detail="A chave de idempotência já foi usada com outro arquivo.") from None
        raise HTTPException(status_code=409, detail="Não foi possível registrar a tarefa. Tente novamente.") from None
    except Exception:
        await session.rollback()
        try:
            await storage.delete(object_key=stored.object_key, user_id=user.id)
        except Exception:
            logger.exception("Falha ao compensar objeto privado após erro de persistência.")
        raise

    await session.refresh(job)
    return WorkerJobStatus.model_validate(job)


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
