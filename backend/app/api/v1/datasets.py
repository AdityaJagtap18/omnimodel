import uuid

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.deps import get_db, require_admin
from app.models.dataset import Dataset
from app.models.user import User
from app.schemas.dataset import DatasetInfo
from app.services import dataset_service

router = APIRouter(prefix="/datasets", tags=["datasets"])


def _to_info(row: Dataset) -> DatasetInfo:
    return DatasetInfo(
        id=str(row.id),
        name=row.name,
        type=row.type,
        format=row.format,
        sample_count=row.sample_count,
        size_on_disk=dataset_service.size_on_disk_label(row),
        validation_status=row.validation_status,
        created_at=row.created_at,
    )


@router.get("", response_model=list[DatasetInfo])
def list_datasets(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    return [_to_info(r) for r in dataset_service.list_datasets(db)]


@router.get("/{dataset_id}", response_model=DatasetInfo)
def get_dataset(dataset_id: uuid.UUID, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    try:
        return _to_info(dataset_service.get_dataset(db, dataset_id))
    except dataset_service.NotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found")


@router.post("", response_model=DatasetInfo, status_code=status.HTTP_202_ACCEPTED)
async def upload_dataset(
    file: UploadFile,
    name: str = Form(...),
    type: str = Form(...),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    file_bytes = await file.read()
    try:
        row = dataset_service.upload_dataset(db, admin.id, file.filename or "upload.jsonl", type, file_bytes)
    except dataset_service.ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail={"detail": str(exc), "code": exc.code}
        ) from exc
    except dataset_service.DuplicateUploadError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"An identical file was already uploaded as dataset {exc.existing_id}",
        ) from exc
    return _to_info(row)


@router.delete("/{dataset_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_dataset(dataset_id: uuid.UUID, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    try:
        dataset_service.delete_dataset(db, dataset_id, actor_id=admin.id)
    except dataset_service.NotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found")
