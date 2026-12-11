import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.deps import get_current_user, get_db, require_admin
from app.models.base_model import BaseModelEntity
from app.models.trained_model import TrainedModel
from app.models.user import User
from app.schemas.common import JobRef
from app.schemas.model import (
    BaseModelInfo,
    CreateBaseModelRequest,
    ModelOption,
    TrainedModelInfo,
    UpdateTrainedModelRequest,
)
from app.services import model_service
from app.services.outbox_service import enqueue_job

router = APIRouter(prefix="/models", tags=["models"])


def _base_to_info(row: BaseModelEntity) -> BaseModelInfo:
    return BaseModelInfo(
        id=row.display_id,
        name=row.name,
        family=row.family,
        parameter_count=row.parameter_count,
        source=row.source,
        source_ref=row.source_ref,
        context_window=row.context_window,
        added_at=row.added_at,
    )


def _trained_to_info(row: TrainedModel, db: Session) -> TrainedModelInfo:
    base = db.get(BaseModelEntity, row.base_model_id)
    return TrainedModelInfo(
        id=row.display_id,
        name=row.name,
        base_model_id=base.display_id if base else "",
        base_model_name=base.name if base else "",
        adaptation_method=row.adaptation_method,
        objective=row.objective,
        task_type=row.task_type,
        size_on_disk=row.size_on_disk_label,
        eval_f1=row.eval_f1,
        status=row.status,
        experiment_id=str(row.experiment_id) if row.experiment_id else None,
        created_at=row.created_at.date(),
        version=row.version_label,
    )


@router.get("/base", response_model=list[BaseModelInfo])
def list_base_models(db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    return [_base_to_info(r) for r in model_service.list_base_models(db)]


@router.get("/base/{model_id}", response_model=BaseModelInfo)
def get_base_model(model_id: uuid.UUID, db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    try:
        return _base_to_info(model_service.get_base_model(db, model_id))
    except model_service.NotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Base model not found")


@router.post("/base", response_model=JobRef, status_code=status.HTTP_202_ACCEPTED)
def create_base_model(
    body: CreateBaseModelRequest, db: Session = Depends(get_db), admin: User = Depends(require_admin)
):
    job = enqueue_job(
        db,
        kind="model_registration",
        queue="default",
        payload=body.model_dump(by_alias=False),
        entity_type="base_model",
        created_by=admin.id,
    )
    db.commit()
    return JobRef(job_id=str(job.id), status=job.status)


@router.get("/trained", response_model=list[TrainedModelInfo])
def list_trained_models(db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    return [_trained_to_info(r, db) for r in model_service.list_trained_models(db)]


@router.get("/trained/{model_id}", response_model=TrainedModelInfo)
def get_trained_model(model_id: uuid.UUID, db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    try:
        return _trained_to_info(model_service.get_trained_model(db, model_id), db)
    except model_service.NotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trained model not found")


@router.put("/trained/{model_id}", response_model=TrainedModelInfo)
def update_trained_model(
    model_id: uuid.UUID,
    body: UpdateTrainedModelRequest,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    try:
        row = model_service.update_trained_model(db, model_id, body.name, body.status)
    except model_service.NotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trained model not found")
    return _trained_to_info(row, db)


@router.delete("/trained/{model_id}", status_code=status.HTTP_204_NO_CONTENT)
def archive_trained_model(model_id: uuid.UUID, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    try:
        model_service.archive_trained_model(db, model_id)
    except model_service.NotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trained model not found")


@router.post("/trained/{display_id}/deploy", response_model=TrainedModelInfo)
def deploy_trained_model(display_id: str, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    try:
        row = model_service.deploy_trained_model(db, admin.id, display_id)
    except model_service.NotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trained model not found")
    except model_service.InvalidStateError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    return _trained_to_info(row, db)


@router.post("/deployments/rollback", response_model=TrainedModelInfo)
def rollback_deployment(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    try:
        row = model_service.rollback_deployment(db, admin.id)
    except model_service.NoPreviousDeploymentError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    return _trained_to_info(row, db)


@router.get("/options", response_model=list[ModelOption])
def get_model_options(db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    options = [ModelOption(id=r.display_id, label=r.name, kind="base") for r in model_service.list_base_models(db)]
    options += [
        ModelOption(id=r.display_id, label=r.name, kind="trained") for r in model_service.list_trained_models(db)
    ]
    return options
