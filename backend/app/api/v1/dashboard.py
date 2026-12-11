from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.deps import get_db, require_admin
from app.models.base_model import BaseModelEntity
from app.models.conversation import Message
from app.models.dataset import Dataset
from app.models.experiment import Experiment
from app.models.job import Job
from app.models.trained_model import TrainedModel
from app.models.user import User
from app.schemas.dashboard import DashboardOverview, InferenceStats, RecentExperiment, RecentInferenceRequest

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/overview", response_model=DashboardOverview)
def get_overview(db: Session = Depends(get_db), _admin: User = Depends(require_admin)) -> DashboardOverview:
    registered_models = db.execute(select(func.count()).select_from(BaseModelEntity)).scalar_one()
    datasets = db.execute(
        select(func.count()).select_from(Dataset).where(Dataset.deleted_at.is_(None))
    ).scalar_one()
    training_jobs_running = db.execute(
        select(func.count()).select_from(Job).where(Job.kind == "training", Job.status == "running")
    ).scalar_one()
    # Deployment has been real since Phase 2.5 (pointer-swap deploy/rollback) -- this counts
    # actual currently-deployed TrainedModel rows, not a placeholder.
    deployed_models = db.execute(
        select(func.count()).select_from(TrainedModel).where(TrainedModel.status == "deployed")
    ).scalar_one()

    recent_rows = db.execute(
        select(Experiment).order_by(Experiment.created_at.desc()).limit(5)
    ).scalars().all()
    recent_experiments = [
        RecentExperiment(
            display_id=e.display_id,
            name=e.name,
            adaptation_method=e.adaptation_method,
            status=e.status,
            final_train_loss=e.final_train_loss,
            created_at=e.created_at,
        )
        for e in recent_rows
    ]

    return DashboardOverview(
        registered_models=registered_models,
        datasets=datasets,
        training_jobs_running=training_jobs_running,
        deployed_models=deployed_models,
        recent_experiments=recent_experiments,
    )


_ASSISTANT_REPLY_FILTER = (Message.role == "assistant", Message.latency_ms.is_not(None))


@router.get("/inference-stats", response_model=InferenceStats)
def get_inference_stats(db: Session = Depends(get_db), _admin: User = Depends(require_admin)) -> InferenceStats:
    total_requests = db.execute(
        select(func.count()).select_from(Message).where(*_ASSISTANT_REPLY_FILTER)
    ).scalar_one()
    avg_latency_ms, avg_token_count = db.execute(
        select(func.avg(Message.latency_ms), func.avg(Message.token_count)).where(*_ASSISTANT_REPLY_FILTER)
    ).one()
    recent_rows = db.execute(
        select(Message)
        .where(*_ASSISTANT_REPLY_FILTER)
        .order_by(Message.created_at.desc())
        .limit(10)
    ).scalars().all()
    recent = [
        RecentInferenceRequest(
            model_id=m.model_id,
            latency_ms=m.latency_ms,
            token_count=m.token_count or 0,
            content_format=m.content_format,
            created_at=m.created_at,
        )
        for m in recent_rows
    ]
    return InferenceStats(
        total_requests=total_requests,
        avg_latency_ms=float(avg_latency_ms) if avg_latency_ms is not None else None,
        avg_token_count=float(avg_token_count) if avg_token_count is not None else None,
        recent=recent,
    )
