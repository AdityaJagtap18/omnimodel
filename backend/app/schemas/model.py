from datetime import date, datetime
from typing import Literal

from pydantic import Field

from app.schemas.common import CamelModel

AdaptationMethod = Literal["full", "lora", "qlora", "dora", "rslora"]
TrainingObjective = Literal["sft", "dpo", "orpo", "distillation", "text-generation", "classification"]
ModelStatus = Literal["deployed", "ready", "retired", "failed"]


class BaseModelInfo(CamelModel):
    id: str
    name: str
    family: str
    parameter_count: str
    source: Literal["huggingface", "local"]
    source_ref: str
    context_window: int
    added_at: datetime


class CreateBaseModelRequest(CamelModel):
    source_ref: str = Field(min_length=1, max_length=500)
    source: Literal["huggingface", "local"]
    name: str | None = None
    family: str | None = None
    parameter_count: str | None = None
    context_window: int | None = None


class TrainedModelInfo(CamelModel):
    id: str
    name: str
    base_model_id: str
    base_model_name: str
    adaptation_method: AdaptationMethod
    objective: TrainingObjective
    task_type: str
    size_on_disk: str | None
    eval_f1: float | None
    status: ModelStatus
    experiment_id: str | None
    created_at: date
    version: str


class UpdateTrainedModelRequest(CamelModel):
    name: str | None = None
    status: ModelStatus | None = None


class ModelOption(CamelModel):
    id: str
    label: str
    kind: Literal["base", "trained"]
