"""RQ job entry point for a benchmark Evaluation Lab run. Thin wrapper around
app.evaluation.orchestrator.run_evaluation -- all the real logic lives there so it can be unit
tested without going through the job queue."""

import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.evaluation.orchestrator import run_evaluation
from app.models.evaluation import EvaluationRun
from app.workers.job_runner import run_job


def run_benchmark_evaluation(job_id: str, payload: dict) -> None:
    run_id = uuid.UUID(payload["run_id"])
    device = payload["device"]

    def _body(db: Session, job):
        run = db.get(EvaluationRun, run_id)
        if run is None:
            raise ValueError("evaluation run row no longer exists")
        if run.status != "queued":
            return
        run.status = "running"
        run.started_at = datetime.now(timezone.utc)
        db.commit()

        try:
            run_evaluation(db, run, device)
        except Exception as exc:  # noqa: BLE001 -- the Job wrapper marks the Job failed; the
            # EvaluationRun row must independently reach "failed" too, or it would stay "running"
            # forever even though the job that was running it already stopped.
            run.status = "failed"
            run.error = str(exc)[:900]
            run.finished_at = datetime.now(timezone.utc)
            db.commit()
            raise

        if run.status not in ("cancelled",):
            run.status = "completed"
        run.finished_at = datetime.now(timezone.utc)
        db.commit()
        job.result = {"run_id": str(run.id), "sample_count": run.sample_count}

    run_job(job_id, _body)
