from datetime import datetime

from app.schemas.common import CamelModel


class EvaluationDatasetInfo(CamelModel):
    id: str
    name: str
    format: str
    task_types: list[str]
    row_count: int
    size_bytes: int
    validation_status: str
    validation_issue_count: int
    created_at: datetime


class EvaluationDatasetUploadResponse(CamelModel):
    dataset: EvaluationDatasetInfo
    issues: list[dict]


class MetricDefinitionInfo(CamelModel):
    name: str
    description: str
    category: str
    task_types: list[str]
    required_inputs: list[str]
    direction: str
    unit: str


class CreateEvaluationRunRequest(CamelModel):
    name: str
    dataset_id: str
    task_type: str
    evaluation_mode: str
    baseline_model_id: str
    candidate_model_id: str
    enabled_metrics: list[str]
    max_new_tokens: int | None = None
    sample_limit: int | None = None


class EvaluationRunInfo(CamelModel):
    id: str
    name: str
    dataset_id: str
    task_type: str
    evaluation_mode: str
    baseline_model_id: str
    baseline_model_label: str | None
    candidate_model_id: str
    candidate_model_label: str | None
    enabled_metrics: list[str]
    generation_config: dict
    status: str
    error: str | None
    sample_count: int | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class ExampleResultInfo(CamelModel):
    example_key: str
    model_role: str
    output_text: str | None
    latency_ms: float | None
    token_count: int | None
    error: str | None


class MetricResultInfo(CamelModel):
    metric_name: str
    model_role: str | None
    example_key: str | None
    value: float | None
    status: str
    error_detail: str | None
    unit: str | None
    direction: str | None


class ComparisonInfo(CamelModel):
    metric_name: str
    baseline_score: float | None
    candidate_score: float | None
    absolute_diff: float | None
    relative_pct: float | None
    n_improved: int | None
    n_regressed: int | None
    n_tied: int | None
    test_method: str | None
    p_value: float | None
    p_value_corrected: float | None
    effect_size: float | None
    ci_low: float | None
    ci_high: float | None
    sample_count: int | None
    assumptions_note: str | None


class EvaluationRunDetail(CamelModel):
    run: EvaluationRunInfo
    comparisons: list[ComparisonInfo]
    aggregate_metrics: list[MetricResultInfo]
