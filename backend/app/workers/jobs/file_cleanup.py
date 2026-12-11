"""
Tombstone cleanup worker: docs/backend/05-job-execution-and-state-machine.md §5.12.
Run periodically (e.g. by a small scheduled command in worker-cpu) over all
`pending`/`failed`-with-retries-left file_tombstones rows. Not tied to the
transactional outbox — this sweeps a status column instead of a queue, since a
tombstone has no natural "owning" API request still waiting on it.
"""

from datetime import datetime, timezone

from sqlalchemy import select

from app.core.storage import delete_physical_file
from app.db.session import SessionLocal
from app.models.file_tombstone import FileTombstone

MAX_ATTEMPTS = 5


def run_cleanup_sweep() -> dict:
    db = SessionLocal()
    processed = {"deleted": 0, "failed": 0, "skipped": 0}
    try:
        rows = (
            db.execute(
                select(FileTombstone).where(FileTombstone.status.in_(["pending", "failed"]))
            )
            .scalars()
            .all()
        )
        for row in rows:
            if row.status == "failed" and row.attempts >= MAX_ATTEMPTS:
                processed["skipped"] += 1
                continue
            row.status = "deleting"
            db.commit()
            try:
                delete_physical_file(row.storage_uri)
                row.status = "deleted"
                row.updated_at = datetime.now(timezone.utc)
                processed["deleted"] += 1
            except Exception as exc:  # noqa: BLE001
                row.attempts += 1
                row.status = "failed"
                row.last_error = str(exc)[:900]
                row.updated_at = datetime.now(timezone.utc)
                processed["failed"] += 1
            db.commit()
    finally:
        db.close()
    return processed
