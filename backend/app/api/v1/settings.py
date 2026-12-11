from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.deps import get_db, require_admin
from app.models.user import User
from app.schemas.settings import PlatformSettingsSchema, UpdatePlatformSettingsRequest
from app.services import settings_service

router = APIRouter(prefix="/admin/settings", tags=["admin-settings"])


@router.get("", response_model=PlatformSettingsSchema)
def get_settings(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    return settings_service.get_settings(db)


@router.put("", response_model=PlatformSettingsSchema)
def update_settings(
    body: UpdatePlatformSettingsRequest, db: Session = Depends(get_db), admin: User = Depends(require_admin)
):
    return settings_service.update_settings(
        db, admin.id, body.platform_name, body.mlflow_tracking_url, body.gpu_acceleration_enabled
    )
