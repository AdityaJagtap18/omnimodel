from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class PlatformSettings(Base):
    """A true singleton row (id is always 1) — matches exactly the three real fields the
    existing Settings screen's General/Hardware sections edit. The Security section's two rows
    (session timeout, 2FA) are static display text in that screen, not inputs, so there is
    nothing to persist for them yet; adding fake editability would itself be fabrication."""

    __tablename__ = "platform_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    platform_name: Mapped[str] = mapped_column(String(255), nullable=False, default="OmniModel")
    mlflow_tracking_url: Mapped[str] = mapped_column(String(500), nullable=False, default="http://localhost:5000")
    gpu_acceleration_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc)
    )
