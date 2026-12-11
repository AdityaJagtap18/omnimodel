import uuid

from sqlalchemy.orm import Session

from app.models.file_tombstone import FileTombstone


def mark_for_deletion(db: Session, entity_type: str, entity_id: uuid.UUID, storage_uri: str) -> FileTombstone:
    """
    Step 1 of docs/backend/05-job-execution-and-state-machine.md §5.12: insert a
    pending tombstone in the SAME transaction as the caller's row-status update.
    The physical file is never touched here. Caller still calls db.commit().
    """
    row = FileTombstone(entity_type=entity_type, entity_id=entity_id, storage_uri=storage_uri, status="pending")
    db.add(row)
    db.flush()
    return row
