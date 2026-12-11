from datetime import datetime
from typing import Literal

from app.schemas.common import CamelModel

ValidationStatus = Literal["processing", "valid", "warnings", "invalid"]


class DatasetInfo(CamelModel):
    id: str
    name: str
    type: str
    format: str
    sample_count: int | None
    size_on_disk: str
    validation_status: ValidationStatus
    created_at: datetime
