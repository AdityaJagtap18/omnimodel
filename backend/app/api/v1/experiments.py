import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.deps import get_current_user, get_db, require_admin
from app.ml import hardware
from app.models.base_model import BaseModelEntity
from app.models.dataset import Dataset
from app.models.experiment import Experiment
from app.models.user import User
from app.schemas.experiment import (
    ExperimentDraft,
    LossHistoryPoint,
    ResourceEstimateRequest,
    ResourceEstimateResponse,
    TrainingExperiment,
)
from app.services import experiment_service

router = APIRouter(prefix="/experiments", tags=["experiments"])


@router.post("/estimate", response_model=ResourceEstimateResponse)
def estimate_resources(
    payload: ResourceEstimateRequest,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    base = db.query(BaseModelEntity).filter(BaseModelEntity.display_id == payload.base_model_id).first()
    if not base:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Base model not found")

    sample_count: int | None = None
    if payload.dataset_id:
        try:
            dataset_uuid = uuid.UUID(payload.dataset_id)
        except ValueError:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found")
        dataset = db.get(Dataset, dataset_uuid)
        if dataset and dataset.deleted_at is None:
            sample_count = dataset.sample_count

    try:
        estimate = hardware.estimate_resources(
            parameter_count=base.parameter_count,
            adaptation_method=payload.adaptation_method,
            sample_count=sample_count,
            epochs=payload.epochs,
            base_model_id=base.display_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))

    return ResourceEstimateResponse(
        estimated_vram_gb=estimate.estimated_vram_gb,
        estimated_duration_minutes=estimate.estimated_duration_minutes,
        estimated_disk_gb=estimate.estimated_disk_gb,
        gpu_compatible=estimate.gpu_compatible,
        notes=estimate.notes,
        basis=estimate.basis,
    )


def _to_training_experiment(db: Session, row: Experiment) -> TrainingExperiment:
    base = db.get(BaseModelEntity, row.base_model_id)
    dataset = db.get(Dataset, row.dataset_id)
    loss_points = experiment_service.get_loss_points(db, row.id)
    duration_minutes = 0
    if row.started_at:
        end = row.completed_at or None
        if end:
            duration_minutes = max(0, round((end - row.started_at).total_seconds() / 60))
    return TrainingExperiment(
        id=row.display_id,
        name=row.name,
        base_model_name=base.name if base else "",
        method=row.adaptation_method.upper(),
        objective=row.objective,
        dataset_name=dataset.name if dataset else "",
        status=row.status,
        cancel_requested=row.cancel_requested,
        started_at=row.started_at.isoformat() if row.started_at else None,
        completed_at=row.completed_at.isoformat() if row.completed_at else None,
        duration_minutes=duration_minutes,
        final_train_loss=row.final_train_loss,
        final_val_loss=row.final_val_loss,
        eval_f1=row.eval_f1,
        exact_match=row.exact_match,
        json_validity=row.json_validity,
        latency_ms=row.latency_ms,
        peak_vram_gb=row.peak_vram_gb,
        adapter_size_mb=row.adapter_size_mb,
        seed=row.seed,
        learning_rate=float(row.hyperparameters.get("learningRate", 0.0)),
        loss_history=[
            LossHistoryPoint(step=lp.step, train_loss=lp.train_loss, val_loss=lp.val_loss) for lp in loss_points
        ],
        error=row.error,
        base_model_revision=row.base_model_revision,
        dataset_version_label=row.dataset_version_label,
        mlflow_run_id=row.mlflow_run_id,
    )


@router.get("", response_model=list[TrainingExperiment])
def list_experiments(db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    rows = experiment_service.list_experiments(db)
    return [_to_training_experiment(db, r) for r in rows]


@router.get("/{display_id}", response_model=TrainingExperiment)
def get_experiment(display_id: str, db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    try:
        row = experiment_service.get_experiment_by_display_id(db, display_id)
    except experiment_service.NotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Experiment not found")
    return _to_training_experiment(db, row)


@router.post("", response_model=TrainingExperiment, status_code=status.HTTP_202_ACCEPTED)
def launch_experiment(
    draft: ExperimentDraft,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    try:
        row = experiment_service.create_experiment(db, admin.id, draft)
    except experiment_service.NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except experiment_service.ValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))
    except experiment_service.VramInsufficientError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "vram_insufficient", "message": str(exc), "notes": exc.notes},
        )
    return _to_training_experiment(db, row)


@router.post("/{display_id}/cancel", response_model=TrainingExperiment)
def cancel_experiment(display_id: str, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    try:
        row = experiment_service.cancel_experiment(db, display_id)
    except experiment_service.NotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Experiment not found")
    except experiment_service.InvalidStateError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=f"Experiment is '{exc}', cannot be cancelled"
        )
    return _to_training_experiment(db, row)
