import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.deps import get_current_user, get_db
from app.models.user import User
from app.schemas.job import JobStatusResponse
from app.services import job_service

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("/{job_id}", response_model=JobStatusResponse)
def get_job(job_id: uuid.UUID, db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    try:
        row = job_service.get_job(db, job_id)
    except job_service.NotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    return JobStatusResponse(
        id=str(row.id),
        kind=row.kind,
        status=row.status,
        progress_pct=row.progress_pct,
        result=row.result,
        error=row.error,
        created_at=row.created_at,
    )
