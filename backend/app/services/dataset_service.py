import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.storage import UnsafeFilenameError, human_size, safe_server_filename, save_bytes, sha256_bytes
from app.models.dataset import Dataset
from app.services.outbox_service import enqueue_job
from app.services.tombstone_service import mark_for_deletion

settings = get_settings()

ALLOWED_DATASET_EXTENSIONS = {"jsonl", "csv", "json"}


class NotFoundError(Exception):
    pass


class ValidationError(Exception):
    def __init__(self, message: str, code: str):
        super().__init__(message)
        self.code = code


class DuplicateUploadError(Exception):
    def __init__(self, existing_id: uuid.UUID):
        self.existing_id = existing_id


def _extension_of(filename: str) -> str:
    return filename.rsplit(".", 1)[-1].lower() if "." in filename else ""


def upload_dataset(
    db: Session,
    user_id: uuid.UUID,
    original_filename: str,
    dataset_type: str,
    file_bytes: bytes,
) -> Dataset:
    if len(file_bytes) == 0:
        raise ValidationError("Uploaded file is empty", "empty_file")
    if len(file_bytes) > settings.max_dataset_upload_bytes:
        raise ValidationError("File exceeds the maximum dataset upload size", "file_too_large")

    extension = _extension_of(original_filename)
    if extension not in ALLOWED_DATASET_EXTENSIONS:
        raise ValidationError(f"Unsupported dataset file type: .{extension}", "unsupported_file_type")

    checksum = sha256_bytes(file_bytes)
    existing = db.execute(
        select(Dataset).where(
            Dataset.checksum_sha256 == checksum,
            Dataset.created_by == user_id,
            Dataset.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise DuplicateUploadError(existing.id)

    dataset_id = uuid.uuid4()
    try:
        server_filename = safe_server_filename(original_filename, extension)
    except UnsafeFilenameError as exc:
        raise ValidationError("Filename contains path traversal or separator characters", "unsafe_filename") from exc
    storage_uri = save_bytes("datasets", str(dataset_id), server_filename, file_bytes)

    dataset_name = original_filename.rsplit(".", 1)[0]
    row = Dataset(
        id=dataset_id,
        name=dataset_name,
        type=dataset_type,
        format=extension,
        validation_status="processing",
        size_bytes=len(file_bytes),
        checksum_sha256=checksum,
        storage_path=storage_uri,
        original_filename=original_filename,
        created_by=user_id,
        created_at=datetime.now(timezone.utc),
    )
    db.add(row)
    db.flush()

    enqueue_job(
        db,
        kind="dataset_validation",
        queue="default",
        payload={"dataset_id": str(dataset_id)},
        entity_type="dataset",
        entity_id=dataset_id,
        created_by=user_id,
        idempotency_key=f"dataset_validation:{dataset_id}",
    )
    db.commit()
    db.refresh(row)
    return row


def list_datasets(db: Session) -> list[Dataset]:
    return list(db.execute(select(Dataset).where(Dataset.deleted_at.is_(None))).scalars().all())


def get_dataset(db: Session, dataset_id: uuid.UUID) -> Dataset:
    row = db.get(Dataset, dataset_id)
    if row is None or row.deleted_at is not None:
        raise NotFoundError(dataset_id)
    return row


def delete_dataset(db: Session, dataset_id: uuid.UUID, actor_id: uuid.UUID | None = None) -> None:
    """Recoverable delete: mark-deleted + tombstone in one transaction; the physical file is untouched here."""
    from app.services.audit_service import write_audit

    row = get_dataset(db, dataset_id)
    row.deleted_at = datetime.now(timezone.utc)
    mark_for_deletion(db, "dataset", row.id, row.storage_path)
    write_audit(db, actor_id, "dataset.deleted", "dataset", str(row.id), {"name": row.name})
    db.commit()


def size_on_disk_label(dataset: Dataset) -> str:
    return human_size(dataset.size_bytes)
