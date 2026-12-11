import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.storage import UnsafeFilenameError, safe_server_filename, save_bytes, sha256_bytes
from app.evaluation.dataset_validator import ValidationResult, validate_dataset
from app.models.evaluation import EvaluationDataset, EvaluationDatasetExample

settings = get_settings()

ALLOWED_EXTENSIONS = {"jsonl", "csv"}


class ValidationFailedError(Exception):
    def __init__(self, result: ValidationResult):
        self.result = result
        super().__init__(f"dataset failed validation: {len(result.issues)} issue(s)")


class UnsupportedFileTypeError(Exception):
    pass


class EmptyFileError(Exception):
    pass


def _next_display_id(db: Session) -> str:
    rows = db.execute(select(EvaluationDataset.display_id)).scalars().all()
    max_n = 0
    for d in rows:
        try:
            max_n = max(max_n, int(d.split("-")[-1]))
        except ValueError:
            continue
    for _ in range(10):
        max_n += 1
        candidate = f"EVALDS-{max_n:03d}"
        if candidate not in rows:
            return candidate
    return f"EVALDS-{uuid.uuid4().hex[:8]}"


def upload_evaluation_dataset(
    db: Session,
    user_id: uuid.UUID,
    original_filename: str,
    file_bytes: bytes,
    default_task_type: str | None,
) -> tuple[EvaluationDataset, ValidationResult]:
    if len(file_bytes) == 0:
        raise EmptyFileError()

    extension = original_filename.rsplit(".", 1)[-1].lower() if "." in original_filename else ""
    if extension not in ALLOWED_EXTENSIONS:
        raise UnsupportedFileTypeError(f".{extension}")

    result = validate_dataset(file_bytes, extension, default_task_type)
    if not result.valid:
        raise ValidationFailedError(result)

    dataset_id = uuid.uuid4()
    server_filename = safe_server_filename(original_filename, extension)
    try:
        storage_uri = save_bytes("evaluation_datasets", str(dataset_id), server_filename, file_bytes)
    except UnsafeFilenameError as exc:
        raise UnsupportedFileTypeError(str(exc)) from exc

    row = EvaluationDataset(
        id=dataset_id,
        display_id=_next_display_id(db),
        name=original_filename.rsplit(".", 1)[0],
        format=extension,
        task_types=result.task_types,
        row_count=len(result.examples),
        size_bytes=len(file_bytes),
        checksum_sha256=sha256_bytes(file_bytes),
        storage_path=storage_uri,
        original_filename=original_filename,
        validation_status="valid",
        validation_errors=[{"row": i.row_index, "field": i.field, "message": i.message} for i in result.issues] or None,
        created_by=user_id,
        created_at=datetime.now(timezone.utc),
    )
    db.add(row)
    db.flush()

    for example in result.examples:
        db.add(EvaluationDatasetExample(dataset_id=dataset_id, **example))

    db.commit()
    db.refresh(row)
    return row, result


def list_evaluation_datasets(db: Session, user_id: uuid.UUID | None = None) -> list[EvaluationDataset]:
    stmt = select(EvaluationDataset).where(EvaluationDataset.deleted_at.is_(None)).order_by(EvaluationDataset.created_at.desc())
    return list(db.execute(stmt).scalars().all())


def get_evaluation_dataset(db: Session, display_id: str) -> EvaluationDataset | None:
    return db.execute(
        select(EvaluationDataset).where(EvaluationDataset.display_id == display_id, EvaluationDataset.deleted_at.is_(None))
    ).scalar_one_or_none()


def get_dataset_examples(db: Session, dataset_id: uuid.UUID) -> list[EvaluationDatasetExample]:
    return list(
        db.execute(
            select(EvaluationDatasetExample)
            .where(EvaluationDatasetExample.dataset_id == dataset_id)
            .order_by(EvaluationDatasetExample.row_index)
        ).scalars().all()
    )
