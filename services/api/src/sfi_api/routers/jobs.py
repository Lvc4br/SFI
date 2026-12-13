import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sfi_api.database import get_session
from sfi_api.dependencies import get_current_user
from sfi_api.models.pdf_extraction_result import PdfExtractionResult
from sfi_api.models.user import User
from sfi_api.models.worker_job import WorkerJob
from sfi_api.schemas.pdf_extraction_result import PdfExtractionResultRead
from sfi_api.schemas.worker_job import WorkerJobStatus

router = APIRouter(prefix="/jobs", tags=["jobs"])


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



@router.get("/{job_id}/pdf-result", response_model=PdfExtractionResultRead)
async def get_pdf_extraction_result(
    job_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> PdfExtractionResultRead:
    result = await session.scalar(
        select(PdfExtractionResult).where(
            PdfExtractionResult.job_id == job_id,
            PdfExtractionResult.user_id == user.id,
        )
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Resultado de extração não encontrado.")
    return PdfExtractionResultRead.model_validate(result)
