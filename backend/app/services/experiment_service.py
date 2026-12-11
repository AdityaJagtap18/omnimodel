import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import mlflow_client
from app.ml import hardware
from app.ml.registry import NotImplementedAdaptationError, require_implemented
from app.models.base_model import BaseModelEntity
from app.models.dataset import Dataset
from app.models.experiment import Experiment, LossPoint
from app.schemas.experiment import ExperimentDraft
from app.services.outbox_service import enqueue_job
from app.services.settings_service import get_settings
from app.workers.queue import get_queue


class NotFoundError(Exception):
    pass


class ValidationError(Exception):
    pass


class VramInsufficientError(Exception):
    def __init__(self, message: str, notes: list[str]):
        super().__init__(message)
        self.notes = notes


class InvalidStateError(Exception):
    pass


def _next_display_id(db: Session) -> str:
    rows = db.execute(select(Experiment.display_id)).scalars().all()
    max_n = 0
    for d in rows:
        try:
            max_n = max(max_n, int(d.split("-")[-1]))
        except ValueError:
            continue
    for _ in range(10):
        max_n += 1
        candidate = f"EXP-{max_n:03d}"
        if candidate not in rows:
            return candidate
    return f"EXP-{uuid.uuid4().hex[:8]}"


def create_experiment(db: Session, actor_id: uuid.UUID | None, draft: ExperimentDraft) -> Experiment:
    # Fine-tuning always dispatches to the "gpu" queue below; a deployment with
    # gpu_acceleration_enabled off has no worker servicing it, so a launched job would sit queued
    # forever with no indication anything is wrong. The frontend already hides/disables this
    # action for that case (features/admin/finetuning) -- this is the server-side backstop.
    if not get_settings(db).gpu_acceleration_enabled:
        raise ValidationError("GPU acceleration is disabled on this deployment. Fine-tuning cannot run here.")

    base = db.execute(select(BaseModelEntity).where(BaseModelEntity.display_id == draft.base_model_id)).scalar_one_or_none()
    if base is None:
        raise NotFoundError("Base model not found")

    try:
        dataset_uuid = uuid.UUID(draft.dataset_id)
    except ValueError:
        raise NotFoundError("Dataset not found")
    dataset = db.get(Dataset, dataset_uuid)
    if dataset is None or dataset.deleted_at is not None:
        raise NotFoundError("Dataset not found")
    if dataset.validation_status != "valid":
        raise ValidationError("Dataset has not passed validation yet")

    try:
        require_implemented(draft.adaptation_method, draft.objective)
    except NotImplementedAdaptationError as exc:
        raise ValidationError(str(exc))

    hp = draft.hyperparameters.model_dump(by_alias=True)
    try:
        estimate = hardware.estimate_resources(
            parameter_count=base.parameter_count,
            adaptation_method=draft.adaptation_method,
            sample_count=dataset.sample_count,
            epochs=draft.hyperparameters.epochs,
            base_model_id=base.display_id,
        )
    except ValueError as exc:
        raise ValidationError(f"Cannot estimate VRAM for this base model: {exc}")
    if not estimate.gpu_compatible:
        raise VramInsufficientError("Estimated VRAM exceeds what's available on this GPU", estimate.notes)

    experiment = Experiment(
        display_id=_next_display_id(db),
        name=draft.name,
        description=draft.description or None,
        created_by=actor_id,
        base_model_id=base.id,
        dataset_id=dataset.id,
        objective=draft.objective,
        adaptation_method=draft.adaptation_method,
        task_type=draft.task_type,
        hyperparameters=hp,
        seed=draft.seed,
        status="queued",
        base_model_revision=base.source_ref,
        dataset_version_label="latest",
        dataset_checksum=dataset.checksum_sha256,
    )
    db.add(experiment)
    db.flush()

    try:
        run_id = mlflow_client.start_run(
            experiment_name="omnimodel",
            run_name=experiment.display_id,
            tags={
                "display_id": experiment.display_id,
                "adaptation_method": experiment.adaptation_method,
                "objective": experiment.objective,
            },
        )
        experiment.mlflow_run_id = run_id
        mlflow_client.log_params(run_id, {"base_model": base.display_id, "dataset": dataset.name, **hp})
    except Exception:
        experiment.mlflow_run_id = None

    job = enqueue_job(
        db,
        kind="training",
        queue="gpu",
        payload={"experiment_id": str(experiment.id)},
        entity_type="experiment",
        entity_id=experiment.id,
        created_by=actor_id,
    )
    experiment.job_id = job.id
    db.commit()
    db.refresh(experiment)
    return experiment


def list_experiments(db: Session) -> list[Experiment]:
    return list(db.execute(select(Experiment).order_by(Experiment.created_at.desc())).scalars().all())


def get_experiment_by_display_id(db: Session, display_id: str) -> Experiment:
    row = db.execute(select(Experiment).where(Experiment.display_id == display_id)).scalar_one_or_none()
    if row is None:
        raise NotFoundError(display_id)
    return row


def get_loss_points(db: Session, experiment_id: uuid.UUID) -> list[LossPoint]:
    return list(
        db.execute(select(LossPoint).where(LossPoint.experiment_id == experiment_id).order_by(LossPoint.step)).scalars().all()
    )


def cancel_experiment(db: Session, display_id: str) -> Experiment:
    experiment = get_experiment_by_display_id(db, display_id)
    if experiment.status not in ("queued", "running"):
        raise InvalidStateError(experiment.status)

    if experiment.status == "queued":
        experiment.status = "cancelled"
        experiment.completed_at = datetime.now(timezone.utc)
        if experiment.job_id:
            try:
                queue = get_queue("gpu")
                job = queue.fetch_job(str(experiment.job_id))
                if job:
                    job.cancel()
            except Exception:
                pass
    else:
        # running: the worker itself transitions to "cancelled" at the next checkpoint boundary
        # (see docs/backend/05-job-execution-and-state-machine.md §5.11) -- never flipped here,
        # to avoid a race with the worker's own terminal-status write.
        experiment.cancel_requested = True

    db.commit()
    db.refresh(experiment)
    return experiment
