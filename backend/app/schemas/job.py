from datetime import datetime
from typing import Any, Literal

from app.schemas.common import CamelModel

JobStatus = Literal["queued", "running", "completed", "failed", "cancelled"]


class JobStatusResponse(CamelModel):
    id: str
    kind: str
    status: JobStatus
    progress_pct: int
    result: dict[str, Any] | None
    error: str | None
    created_at: datetime
