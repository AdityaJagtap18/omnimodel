import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.evaluation import (
    EvaluationComparison,
    EvaluationDataset,
    EvaluationExampleResult,
    EvaluationMetricResult,
    EvaluationRun,
)
from app.services.outbox_service import enqueue_job
from app.services.settings_service import get_settings


class NotFoundError(Exception):
    pass


class InvalidConfigError(Exception):
    def __init__(self, message: str, code: str):
        super().__init__(message)
        self.code = code


DEFAULT_GENERATION_CONFIG = {
    "max_new_tokens": 256,
    "temperature": 0.0,
    "sample_limit": 50,
    "seed": 42,
    "include_context": False,
}


def _next_display_id(db: Session) -> str:
    rows = db.execute(select(EvaluationRun.display_id)).scalars().all()
    max_n = 0
    for d in rows:
        try:
            max_n = max(max_n, int(d.split("-")[-1]))
        except ValueError:
            continue
    for _ in range(10):
        max_n += 1
        candidate = f"EVAL-{max_n:03d}"
        if candidate not in rows:
            return candidate
    return f"EVAL-{uuid.uuid4().hex[:8]}"


def create_evaluation_run(
    db: Session,
    user_id: uuid.UUID,
    name: str,
    dataset_display_id: str,
    task_type: str,
    evaluation_mode: str,
    baseline_model_id: str,
    candidate_model_id: str,
    enabled_metrics: list[str],
    generation_config: dict | None = None,
) -> EvaluationRun:
    # Benchmark evaluation runs always dispatch to the "gpu" queue below; see the matching guard
    # in app/services/experiment_service.py::create_experiment for why this must be rejected
    # up front rather than left to queue forever on a deployment with no GPU worker.
    if not get_settings(db).gpu_acceleration_enabled:
        raise InvalidConfigError(
            "GPU acceleration is disabled on this deployment. Benchmark evaluation cannot run here.",
            "gpu_disabled",
        )

    dataset = db.execute(
        select(EvaluationDataset).where(EvaluationDataset.display_id == dataset_display_id, EvaluationDataset.deleted_at.is_(None))
    ).scalar_one_or_none()
    if dataset is None:
        raise NotFoundError(f"evaluation dataset not found: {dataset_display_id}")
    if task_type not in dataset.task_types:
        raise InvalidConfigError(
            f"dataset {dataset_display_id} has no examples of task_type {task_type!r} (it has: {dataset.task_types})",
            "task_type_not_in_dataset",
        )
    if evaluation_mode == "end_to_end_rag":
        # Genuine end-to-end RAG evaluation needs dataset rows tied to a real Document already
        # indexed in this application's own retrieval pipeline (app/services/retrieval_service.py),
        # which a generic uploaded JSONL/CSV evaluation dataset has no way to reference. Rather than
        # silently falling back to "rag" mode's dataset-supplied-context behavior and calling it
        # end-to-end, this mode is refused outright. See docs/product/OMNIMODEL_EVALUATION_FRAMEWORK.md
        # §Scope for the reasoning; "rag" mode (dataset-supplied reference_context) is the closest
        # implemented equivalent.
        raise InvalidConfigError(
            "end_to_end_rag mode is not implemented: it requires dataset rows linked to a real "
            "indexed Document, which the generic evaluation dataset format does not support. Use "
            "'rag' mode (context supplied from the dataset's own reference_context field) instead.",
            "end_to_end_rag_not_implemented",
        )
    if evaluation_mode not in ("model_only", "rag", "generation"):
        raise InvalidConfigError(f"unknown evaluation_mode: {evaluation_mode!r}", "invalid_evaluation_mode")
    if baseline_model_id == candidate_model_id:
        raise InvalidConfigError("baseline and candidate must be different models", "same_model")
    if not enabled_metrics:
        raise InvalidConfigError("at least one metric must be enabled", "no_metrics")

    config = {**DEFAULT_GENERATION_CONFIG, **(generation_config or {})}

    run = EvaluationRun(
        display_id=_next_display_id(db),
        name=name,
        dataset_id=dataset.id,
        task_type=task_type,
        evaluation_mode=evaluation_mode,
        baseline_model_id=baseline_model_id,
        candidate_model_id=candidate_model_id,
        generation_config=config,
        enabled_metrics=enabled_metrics,
        status="queued",
        created_by=user_id,
        created_at=datetime.now(timezone.utc),
    )
    db.add(run)
    db.flush()

    job = enqueue_job(
        db,
        kind="evaluation_run",
        queue="gpu",
        payload={"run_id": str(run.id), "device": "cuda:0"},
        entity_type="evaluation_run",
        entity_id=run.id,
        created_by=user_id,
    )
    run.job_id = job.id
    db.commit()
    db.refresh(run)
    return run


def list_evaluation_runs(db: Session) -> list[EvaluationRun]:
    return list(db.execute(select(EvaluationRun).order_by(EvaluationRun.created_at.desc())).scalars().all())


def get_evaluation_run(db: Session, display_id: str) -> EvaluationRun | None:
    return db.execute(select(EvaluationRun).where(EvaluationRun.display_id == display_id)).scalar_one_or_none()


def request_cancel(db: Session, run: EvaluationRun) -> None:
    if run.status not in ("queued", "running"):
        raise InvalidConfigError(f"cannot cancel a run in status {run.status!r}", "invalid_status_for_cancel")
    run.cancel_requested = True
    db.commit()


def get_example_results(db: Session, run_id: uuid.UUID) -> list[EvaluationExampleResult]:
    return list(
        db.execute(select(EvaluationExampleResult).where(EvaluationExampleResult.run_id == run_id)).scalars().all()
    )


def get_metric_results(db: Session, run_id: uuid.UUID) -> list[EvaluationMetricResult]:
    return list(
        db.execute(select(EvaluationMetricResult).where(EvaluationMetricResult.run_id == run_id)).scalars().all()
    )


def get_comparisons(db: Session, run_id: uuid.UUID) -> list[EvaluationComparison]:
    return list(
        db.execute(select(EvaluationComparison).where(EvaluationComparison.run_id == run_id)).scalars().all()
    )
