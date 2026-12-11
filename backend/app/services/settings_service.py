import uuid

from sqlalchemy.orm import Session

from app.models.platform_settings import PlatformSettings
from app.services.audit_service import write_audit

SINGLETON_ID = 1


def get_settings(db: Session) -> PlatformSettings:
    row = db.get(PlatformSettings, SINGLETON_ID)
    if row is None:
        row = PlatformSettings(id=SINGLETON_ID)
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def update_settings(
    db: Session,
    actor_id: uuid.UUID,
    platform_name: str,
    mlflow_tracking_url: str,
    gpu_acceleration_enabled: bool,
) -> PlatformSettings:
    row = get_settings(db)
    before = {
        "platform_name": row.platform_name,
        "mlflow_tracking_url": row.mlflow_tracking_url,
        "gpu_acceleration_enabled": row.gpu_acceleration_enabled,
    }
    row.platform_name = platform_name
    row.mlflow_tracking_url = mlflow_tracking_url
    row.gpu_acceleration_enabled = gpu_acceleration_enabled
    after = {
        "platform_name": row.platform_name,
        "mlflow_tracking_url": row.mlflow_tracking_url,
        "gpu_acceleration_enabled": row.gpu_acceleration_enabled,
    }
    write_audit(db, actor_id, "settings.updated", "platform_settings", str(SINGLETON_ID), {"before": before, "after": after})
    db.commit()
    db.refresh(row)
    return row
