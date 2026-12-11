"""
Outbox dispatcher: docs/backend/05-job-execution-and-state-machine.md §5.7-§5.8.
Polls `outbox WHERE dispatched = false`, calls queue.enqueue(..., job_id=outbox_row.id)
(RQ refuses a duplicate job id, giving idempotent dispatch even under a race), and
marks the row dispatched only after RQ confirms the enqueue.
"""

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.outbox import Outbox
from app.workers.queue import get_queue

_JOB_KIND_TO_FUNCTION = {
    "ping": "app.workers.jobs.ping.run_ping",
    "dataset_validation": "app.workers.jobs.dataset_validation_stub.run_dataset_validation",
    "model_registration": "app.workers.jobs.model_registration_stub.run_model_registration",
    "document_processing": "app.workers.jobs.document_processing.run_document_processing",
    "training": "app.workers.jobs.training.run_training",
    "chat_inference": "app.workers.jobs.inference.run_chat_inference",
    "compare_inference": "app.workers.jobs.inference.run_compare_inference",
    "evaluation_run": "app.workers.jobs.evaluation.run_benchmark_evaluation",
}


def dispatch_pending(batch_size: int = 50) -> int:
    db = SessionLocal()
    dispatched_count = 0
    try:
        rows = (
            db.execute(
                select(Outbox).where(Outbox.dispatched.is_(False)).order_by(Outbox.created_at).limit(batch_size)
            )
            .scalars()
            .all()
        )
        for row in rows:
            fn_path = _JOB_KIND_TO_FUNCTION.get(row.job_kind)
            if fn_path is None:
                continue
            queue = get_queue(row.queue)
            queue.enqueue(fn_path, str(row.job_id), row.payload, job_id=str(row.job_id))
            row.dispatched = True
            db.commit()
            dispatched_count += 1
    finally:
        db.close()
    return dispatched_count
