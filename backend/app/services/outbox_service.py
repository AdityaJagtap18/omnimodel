import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.job import Job
from app.models.outbox import Outbox


def enqueue_job(
    db: Session,
    kind: str,
    queue: str,
    payload: dict,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    created_by: uuid.UUID | None = None,
    idempotency_key: str | None = None,
) -> Job:
    """
    Writes the `jobs` row and the `outbox` row in the same DB transaction as the
    caller's other writes (caller must still call db.commit()) — see
    docs/backend/05-job-execution-and-state-machine.md §5.7. The actual RQ enqueue
    happens later, in the dispatcher, never here.
    """
    job = Job(
        kind=kind,
        queue=queue,
        status="queued",
        entity_type=entity_type,
        entity_id=entity_id,
        created_by=created_by,
        idempotency_key=idempotency_key,
        created_at=datetime.now(timezone.utc),
    )
    db.add(job)
    db.flush()

    outbox_row = Outbox(job_kind=kind, queue=queue, payload=payload, job_id=job.id, dispatched=False)
    db.add(outbox_row)
    db.flush()
    return job
