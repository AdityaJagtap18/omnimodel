import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class TrainedModel(Base):
    """
    Adaptation method (full|lora|qlora|dora|rslora) and training objective
    (sft|dpo|orpo|distillation|text-generation|classification) are kept as
    separate columns per docs/backend/01-repository-audit.md §1.3 — never merged.
    """

    __tablename__ = "trained_models"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    display_id: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    base_model_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("base_models.id"), nullable=False)
    adaptation_method: Mapped[str] = mapped_column(String(20), nullable=False)  # full|lora|qlora|dora|rslora
    objective: Mapped[str] = mapped_column(String(30), nullable=False)  # sft|dpo|orpo|distillation|...
    task_type: Mapped[str] = mapped_column(String(30), nullable=False)
    training_config_ref: Mapped[str | None] = mapped_column(String(500), nullable=True)
    artifact_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    version_label: Mapped[str] = mapped_column(String(50), nullable=False, default="v1")
    size_on_disk_label: Mapped[str | None] = mapped_column(String(50), nullable=True)
    eval_f1: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ready")  # deployed|ready|retired|failed
    experiment_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
