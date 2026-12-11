"""Evaluation Lab schema: a dataset-driven, persisted benchmark evaluation, distinct from the
ephemeral ad hoc Quick Comparison (app/workers/jobs/inference.py::run_compare_inference). See
docs/product/OMNIMODEL_EVALUATION_FRAMEWORK.md for the full architecture this schema backs.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import BigInteger, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class EvaluationDataset(Base):
    """An uploaded, validated benchmark dataset (JSONL/CSV). Reuses the same storage and checksum
    conventions as app/models/dataset.py's fine-tuning Dataset, but is a distinct entity: an
    evaluation dataset carries reference outputs/ground truth, a fine-tuning dataset does not."""

    __tablename__ = "evaluation_datasets"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    display_id: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)  # "EVALDS-001"
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    format: Mapped[str] = mapped_column(String(20), nullable=False)  # jsonl|csv
    task_types: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    checksum_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    storage_path: Mapped[str] = mapped_column(String(1000), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(500), nullable=False)
    validation_status: Mapped[str] = mapped_column(String(20), nullable=False, default="processing")
    # processing|valid|invalid
    validation_errors: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EvaluationDatasetExample(Base):
    """One row of an evaluation dataset, normalized out of the uploaded JSONL/CSV so the
    orchestrator and metric engine never re-parse the source file."""

    __tablename__ = "evaluation_dataset_examples"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("evaluation_datasets.id"), nullable=False, index=True
    )
    example_key: Mapped[str] = mapped_column(String(255), nullable=False)  # the row's own "id", or "row-{n}"
    row_index: Mapped[int] = mapped_column(Integer, nullable=False)
    task_type: Mapped[str] = mapped_column(String(30), nullable=False)
    input: Mapped[str] = mapped_column(Text, nullable=False)
    reference_output: Mapped[str | None] = mapped_column(Text, nullable=True)
    reference_context: Mapped[list | None] = mapped_column(JSONB, nullable=True)  # list[str] relevant passages
    expected_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    row_metadata: Mapped[dict | None] = mapped_column(JSONB, nullable=True)  # `metadata` is a reserved Base attr


class EvaluationRun(Base):
    """A persisted, reproducible benchmark evaluation: exactly one baseline model and one
    candidate model, evaluated against the same dataset with the same configuration. Multiple
    candidates are supported by launching one EvaluationRun per candidate against the same
    baseline+dataset+config (see docs/product/OMNIMODEL_EVALUATION_FRAMEWORK.md §Scope for why
    this run shares one baseline rather than modeling N-way runs directly)."""

    __tablename__ = "evaluation_runs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    display_id: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)  # "EVAL-001"
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("evaluation_datasets.id"), nullable=False
    )
    task_type: Mapped[str] = mapped_column(String(30), nullable=False)
    evaluation_mode: Mapped[str] = mapped_column(String(30), nullable=False)
    # model_only | rag | end_to_end_rag | generation

    baseline_model_id: Mapped[str] = mapped_column(String(100), nullable=False)  # a model's display_id
    baseline_model_label: Mapped[str | None] = mapped_column(String(255), nullable=True)
    candidate_model_id: Mapped[str] = mapped_column(String(100), nullable=False)
    candidate_model_label: Mapped[str | None] = mapped_column(String(255), nullable=True)

    generation_config: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    # {max_new_tokens, temperature, top_p, sample_limit, seed, include_context}
    enabled_metrics: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)

    status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued", index=True)
    # queued|running|completed|failed|cancelled
    cancel_requested: Mapped[bool] = mapped_column(default=False)
    error: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    sample_count: Mapped[int | None] = mapped_column(Integer, nullable=True)  # actual examples evaluated

    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    job_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("jobs.id"), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EvaluationExampleResult(Base):
    """One model's real generated output for one dataset example, within one run."""

    __tablename__ = "evaluation_example_results"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("evaluation_runs.id"), nullable=False, index=True)
    example_key: Mapped[str] = mapped_column(String(255), nullable=False)
    model_role: Mapped[str] = mapped_column(String(20), nullable=False)  # baseline|candidate
    output_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    retrieved_context: Mapped[list | None] = mapped_column(JSONB, nullable=True)  # for rag/end_to_end_rag modes
    latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    token_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error: Mapped[str | None] = mapped_column(String(1000), nullable=True)


class EvaluationMetricResult(Base):
    """One metric's value for one (model_role, example_key) pair, or an aggregate row when
    example_key is null. `status` is never silently omitted -- a metric that could not be
    computed is a real, visible row, not a missing one or a fabricated zero."""

    __tablename__ = "evaluation_metric_results"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("evaluation_runs.id"), nullable=False, index=True)
    metric_name: Mapped[str] = mapped_column(String(100), nullable=False)
    model_role: Mapped[str | None] = mapped_column(String(20), nullable=True)  # baseline|candidate|null
    example_key: Mapped[str | None] = mapped_column(String(255), nullable=True)  # null = aggregate
    value: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    # calculated|not_applicable|missing_ground_truth|insufficient_data|failed|unsupported
    error_detail: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    unit: Mapped[str | None] = mapped_column(String(30), nullable=True)
    direction: Mapped[str | None] = mapped_column(String(20), nullable=True)  # higher_is_better|lower_is_better


class EvaluationComparison(Base):
    """The paired baseline-vs-candidate statistical comparison for one metric, computed once per
    (run, metric) over every example both models were scored on."""

    __tablename__ = "evaluation_comparisons"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("evaluation_runs.id"), nullable=False, index=True)
    metric_name: Mapped[str] = mapped_column(String(100), nullable=False)
    baseline_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    candidate_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    absolute_diff: Mapped[float | None] = mapped_column(Float, nullable=True)
    relative_pct: Mapped[float | None] = mapped_column(Float, nullable=True)  # null when baseline_score == 0
    n_improved: Mapped[int | None] = mapped_column(Integer, nullable=True)
    n_regressed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    n_tied: Mapped[int | None] = mapped_column(Integer, nullable=True)
    test_method: Mapped[str | None] = mapped_column(String(50), nullable=True)
    p_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    p_value_corrected: Mapped[float | None] = mapped_column(Float, nullable=True)  # Holm-corrected, if >1 metric tested
    effect_size: Mapped[float | None] = mapped_column(Float, nullable=True)
    ci_low: Mapped[float | None] = mapped_column(Float, nullable=True)
    ci_high: Mapped[float | None] = mapped_column(Float, nullable=True)
    sample_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    assumptions_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
