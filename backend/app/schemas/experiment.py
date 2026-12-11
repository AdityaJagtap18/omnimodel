from datetime import date, datetime
from typing import Literal

from pydantic import Field

from app.schemas.common import CamelModel
from app.schemas.model import AdaptationMethod, TrainingObjective

TaskType = Literal["chat-instruction", "text-generation", "classification", "extraction-json"]
TrainingJobStatus = Literal["queued", "running", "completed", "failed", "cancelled"]


class ResourceEstimateRequest(CamelModel):
    base_model_id: str = Field(min_length=1)
    adaptation_method: AdaptationMethod
    dataset_id: str | None = None
    epochs: int = Field(default=3, ge=1, le=100)


class ResourceEstimateResponse(CamelModel):
    estimated_vram_gb: float
    estimated_duration_minutes: int
    estimated_disk_gb: float
    gpu_compatible: bool
    notes: list[str]
    basis: Literal["measured", "estimated"]


class HyperparametersSchema(CamelModel):
    learning_rate: float
    epochs: int = Field(ge=1, le=100)
    batch_size: int = Field(ge=1, le=512)
    lora_rank: int | None = None
    lora_alpha: int | None = None
    lora_dropout: float | None = None
    quantization_bits: Literal[4, 8, 16] | None = None
    warmup_ratio: float
    max_seq_length: int = Field(ge=16, le=131072)


class ExperimentDraft(CamelModel):
    name: str = Field(min_length=1, max_length=255)
    description: str = ""
    base_model_id: str = Field(min_length=1)
    objective: TrainingObjective
    adaptation_method: AdaptationMethod
    task_type: TaskType
    dataset_id: str
    hyperparameters: HyperparametersSchema
    seed: int = 42


class FineTuningMethodDescriptor(CamelModel):
    id: AdaptationMethod
    label: str
    summary: str
    implemented: bool
    compatible_objectives: list[TrainingObjective]


class TrainingExperiment(CamelModel):
    id: str
    name: str
    base_model_name: str
    method: str
    objective: TrainingObjective
    dataset_name: str
    status: TrainingJobStatus
    cancel_requested: bool
    started_at: str | None
    completed_at: str | None = None
    duration_minutes: int
    final_train_loss: float | None
    final_val_loss: float | None
    eval_f1: float | None
    exact_match: float | None
    json_validity: float | None
    latency_ms: float | None
    peak_vram_gb: float | None
    adapter_size_mb: float | None
    seed: int
    learning_rate: float
    loss_history: list["LossHistoryPoint"]
    error: str | None = None
    base_model_revision: str | None = None
    dataset_version_label: str | None = None
    mlflow_run_id: str | None = None


class LossHistoryPoint(CamelModel):
    step: int
    train_loss: float
    val_loss: float | None
