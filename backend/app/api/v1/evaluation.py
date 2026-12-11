from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.deps import get_db, require_admin
from app.evaluation import registry
from app.evaluation.metrics import retrieval_metrics
from app.models.evaluation import EvaluationDataset, EvaluationExampleResult, EvaluationMetricResult, EvaluationRun
from app.models.user import User
from app.schemas.evaluation import (
    ComparisonInfo,
    CreateEvaluationRunRequest,
    EvaluationDatasetInfo,
    EvaluationDatasetUploadResponse,
    EvaluationRunDetail,
    EvaluationRunInfo,
    ExampleResultInfo,
    MetricDefinitionInfo,
    MetricResultInfo,
)
from app.services import evaluation_dataset_service, evaluation_run_service

router = APIRouter(prefix="/evaluation", tags=["evaluation"])


def _dataset_to_info(row: EvaluationDataset) -> EvaluationDatasetInfo:
    return EvaluationDatasetInfo(
        id=row.display_id, name=row.name, format=row.format, task_types=row.task_types,
        row_count=row.row_count, size_bytes=row.size_bytes, validation_status=row.validation_status,
        validation_issue_count=len(row.validation_errors or []), created_at=row.created_at,
    )


def _run_to_info(row: EvaluationRun) -> EvaluationRunInfo:
    dataset_display_id = None
    return EvaluationRunInfo(
        id=row.display_id, name=row.name, dataset_id=str(row.dataset_id), task_type=row.task_type,
        evaluation_mode=row.evaluation_mode, baseline_model_id=row.baseline_model_id,
        baseline_model_label=row.baseline_model_label, candidate_model_id=row.candidate_model_id,
        candidate_model_label=row.candidate_model_label, enabled_metrics=row.enabled_metrics,
        generation_config=row.generation_config, status=row.status, error=row.error,
        sample_count=row.sample_count, created_at=row.created_at, started_at=row.started_at,
        finished_at=row.finished_at,
    )


@router.get("/metrics", response_model=list[MetricDefinitionInfo])
def list_metrics(task_type: str | None = None, _admin: User = Depends(require_admin)):
    defs = registry.metrics_for_task_loaded(task_type) if task_type else registry.all_metrics_loaded()
    infos = [
        MetricDefinitionInfo(
            name=m.name, description=m.description, category=m.category, task_types=list(m.task_types),
            required_inputs=list(m.required_inputs), direction=m.direction, unit=m.unit,
        )
        for m in defs
    ]
    if not task_type or task_type == "rag_question_answering":
        for name in retrieval_metrics.RETRIEVAL_METRIC_FUNCTIONS:
            infos.append(
                MetricDefinitionInfo(
                    name=name, description="RAG retrieval metric (see docs/product/EVALUATION_METRIC_REFERENCE.md).",
                    category="retrieval", task_types=["rag_question_answering"], required_inputs=["reference_context"],
                    direction="higher_is_better", unit="fraction",
                )
            )
    return infos


@router.get("/datasets", response_model=list[EvaluationDatasetInfo])
def list_datasets(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    return [_dataset_to_info(r) for r in evaluation_dataset_service.list_evaluation_datasets(db)]


@router.post("/datasets", response_model=EvaluationDatasetUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_dataset(
    file: UploadFile,
    default_task_type: str | None = Form(None),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    file_bytes = await file.read()
    try:
        row, result = evaluation_dataset_service.upload_evaluation_dataset(
            db, admin.id, file.filename or "upload.jsonl", file_bytes, default_task_type
        )
    except evaluation_dataset_service.EmptyFileError:
        raise HTTPException(status_code=422, detail="Uploaded file is empty")
    except evaluation_dataset_service.UnsupportedFileTypeError as exc:
        raise HTTPException(status_code=422, detail=f"Unsupported file type: {exc}")
    except evaluation_dataset_service.ValidationFailedError as exc:
        raise HTTPException(
            status_code=422,
            detail={"message": "dataset failed validation", "issues": [i.__dict__ for i in exc.result.issues]},
        )
    issues = [{"row": i["row"], "field": i["field"], "message": i["message"]} for i in (row.validation_errors or [])]
    return EvaluationDatasetUploadResponse(dataset=_dataset_to_info(row), issues=issues)


@router.get("/runs", response_model=list[EvaluationRunInfo])
def list_runs(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    return [_run_to_info(r) for r in evaluation_run_service.list_evaluation_runs(db)]


@router.post("/runs", response_model=EvaluationRunInfo, status_code=status.HTTP_202_ACCEPTED)
def create_run(
    body: CreateEvaluationRunRequest, db: Session = Depends(get_db), admin: User = Depends(require_admin)
):
    gen_config = {}
    if body.max_new_tokens is not None:
        gen_config["max_new_tokens"] = body.max_new_tokens
    if body.sample_limit is not None:
        gen_config["sample_limit"] = body.sample_limit
    try:
        run = evaluation_run_service.create_evaluation_run(
            db, admin.id, body.name, body.dataset_id, body.task_type, body.evaluation_mode,
            body.baseline_model_id, body.candidate_model_id, body.enabled_metrics, gen_config,
        )
    except evaluation_run_service.NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except evaluation_run_service.InvalidConfigError as exc:
        raise HTTPException(status_code=422, detail={"detail": str(exc), "code": exc.code})
    return _run_to_info(run)


@router.get("/runs/{run_id}", response_model=EvaluationRunDetail)
def get_run(run_id: str, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    run = evaluation_run_service.get_evaluation_run(db, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Evaluation run not found")
    comparisons = evaluation_run_service.get_comparisons(db, run.id)
    aggregates = [
        m for m in evaluation_run_service.get_metric_results(db, run.id) if m.example_key is None
    ]
    return EvaluationRunDetail(
        run=_run_to_info(run),
        comparisons=[
            ComparisonInfo(
                metric_name=c.metric_name, baseline_score=c.baseline_score, candidate_score=c.candidate_score,
                absolute_diff=c.absolute_diff, relative_pct=c.relative_pct, n_improved=c.n_improved,
                n_regressed=c.n_regressed, n_tied=c.n_tied, test_method=c.test_method, p_value=c.p_value,
                p_value_corrected=c.p_value_corrected, effect_size=c.effect_size, ci_low=c.ci_low,
                ci_high=c.ci_high, sample_count=c.sample_count, assumptions_note=c.assumptions_note,
            )
            for c in comparisons
        ],
        aggregate_metrics=[
            MetricResultInfo(
                metric_name=m.metric_name, model_role=m.model_role, example_key=m.example_key, value=m.value,
                status=m.status, error_detail=m.error_detail, unit=m.unit, direction=m.direction,
            )
            for m in aggregates
        ],
    )


@router.get("/runs/{run_id}/examples", response_model=list[ExampleResultInfo])
def get_run_examples(
    run_id: str, offset: int = 0, limit: int = 50, db: Session = Depends(get_db), _admin: User = Depends(require_admin)
):
    run = evaluation_run_service.get_evaluation_run(db, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Evaluation run not found")
    results = evaluation_run_service.get_example_results(db, run.id)
    page = results[offset : offset + limit]
    return [
        ExampleResultInfo(
            example_key=r.example_key, model_role=r.model_role, output_text=r.output_text,
            latency_ms=r.latency_ms, token_count=r.token_count, error=r.error,
        )
        for r in page
    ]


@router.post("/runs/{run_id}/cancel", response_model=EvaluationRunInfo)
def cancel_run(run_id: str, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    run = evaluation_run_service.get_evaluation_run(db, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Evaluation run not found")
    try:
        evaluation_run_service.request_cancel(db, run)
    except evaluation_run_service.InvalidConfigError as exc:
        raise HTTPException(status_code=422, detail={"detail": str(exc), "code": exc.code})
    return _run_to_info(run)
