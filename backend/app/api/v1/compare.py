from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.deps import get_current_user, get_db
from app.models.user import User
from app.schemas.compare import CompareRequest, CompareResponse
from app.services import compare_service

router = APIRouter(prefix="/compare", tags=["compare"])


@router.post("", response_model=CompareResponse, status_code=status.HTTP_202_ACCEPTED)
def run_compare(body: CompareRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        job = compare_service.run_compare(db, user.id, body.prompt, body.base_model_id, body.trained_model_id)
    except compare_service.ValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    return CompareResponse(job_id=str(job.id), status=job.status)
