import uuid
from collections.abc import Callable
from datetime import datetime, timezone

from app.db.session import SessionLocal
from app.models.job import Job


def run_job(job_id: str, body: Callable) -> None:
    """
    Shared job-lifecycle wrapper: marks the job running (first statement, per
    docs/backend/05-job-execution-and-state-machine.md §5.3), re-checks idempotency,
    runs `body(db, job)`, and sets completed/failed in a try/finally. `body` may set
    `job.result` itself; this wrapper only manages status/timestamps.
    """
    db = SessionLocal()
    try:
        job = db.get(Job, uuid.UUID(job_id))
        if job is None:
            return
        if job.status not in ("queued",):
            # Already running/completed/cancelled — some other worker or a retry already handled it.
            return

        job.status = "running"
        job.started_at = datetime.now(timezone.utc)
        job.last_heartbeat_at = job.started_at
        db.commit()

        try:
            body(db, job)
            job.status = "completed"
        except Exception as exc:  # noqa: BLE001 — convert to a safe, user-facing message
            job.status = "failed"
            job.error = str(exc)[:900]
        finally:
            job.finished_at = datetime.now(timezone.utc)
            job.progress_pct = 100
            db.commit()
    finally:
        db.close()
