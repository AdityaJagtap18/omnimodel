from app.schemas.common import CamelModel


class PlatformSettingsSchema(CamelModel):
    platform_name: str
    mlflow_tracking_url: str
    gpu_acceleration_enabled: bool


class UpdatePlatformSettingsRequest(CamelModel):
    platform_name: str
    mlflow_tracking_url: str
    gpu_acceleration_enabled: bool
