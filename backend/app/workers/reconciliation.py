"""
Stale-job recovery: docs/backend/05-job-execution-and-state-machine.md §5.10.
Finds `jobs` rows stuck `running` past a heartbeat timeout with no live RQ job
and marks them failed — run on worker startup and on a timer.
"""

from datetime import datetime, timedelta, timezone

from rq.job import Job as RQJob
from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.job import Job
from app.workers.queue import get_redis

DEFAULT_HEARTBEAT_TIMEOUT_SECONDS = 30  # CPU jobs are expected to be fast (§5.10)


def reconcile_stale_jobs(heartbeat_timeout_seconds: int = DEFAULT_HEARTBEAT_TIMEOUT_SECONDS) -> int:
    db = SessionLocal()
    reconciled = 0
    try:
        cutoff = datetime.now(timezone.utc) - timedelta(seconds=heartbeat_timeout_seconds)
        candidates = (
            db.execute(select(Job).where(Job.status == "running", Job.last_heartbeat_at < cutoff)).scalars().all()
        )
        redis_conn = get_redis()
        for job in candidates:
            try:
                RQJob.fetch(str(job.id), connection=redis_conn)
                still_live = True
            except Exception:  # noqa: BLE001 — not found in RQ's registry
                still_live = False
            if not still_live:
                job.status = "failed"
                job.error = "worker crashed or was killed; no heartbeat"
                job.finished_at = datetime.now(timezone.utc)
                reconciled += 1
        db.commit()
    finally:
        db.close()
    return reconciled
