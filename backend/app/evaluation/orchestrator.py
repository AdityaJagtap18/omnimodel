"""Evaluation run orchestrator (framework spec §5, "Evaluation Orchestrator" + "Metric Execution
Engine" + "Aggregation Engine"). Runs inside the GPU worker (same device as training/inference --
single-GPU FIFO, never two models loaded at once): loads the baseline model once, generates every
example's output, releases it, then does the same for the candidate model (framework spec §10's
exact prescribed sequence) -- never loading both models into GPU memory simultaneously.

Metric computation and statistical comparison run on CPU, after both models' outputs are already
persisted, so a GPU failure partway through never loses already-computed results.
"""

import time
import uuid
from collections import Counter
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.evaluation import registry, statistics
from app.evaluation.metrics import classification_metrics, retrieval_metrics
from app.models.evaluation import (
    EvaluationComparison,
    EvaluationDatasetExample,
    EvaluationExampleResult,
    EvaluationMetricResult,
    EvaluationRun,
)
from app.workers.jobs.inference import _resolve_model


class CancelledError(Exception):
    pass


def _build_messages(example: EvaluationDatasetExample, evaluation_mode: str) -> list[dict]:
    system = "You are a helpful assistant for document question-answering and data extraction."
    content = example.input
    if evaluation_mode == "rag" and example.reference_context:
        context_block = "\n\n".join(example.reference_context)
        content = f"Context:\n{context_block}\n\nUsing only the context above, answer this question: {example.input}"
    if example.task_type == "classification" and example.row_metadata and example.row_metadata.get("labels"):
        labels = ", ".join(example.row_metadata["labels"])
        content = f"{content}\n\nAnswer with exactly one of these labels: {labels}"
    if example.task_type in ("information_extraction", "structured_json_generation"):
        content = f"{content}\n\nRespond with a single JSON object only."
    return [{"role": "system", "content": system}, {"role": "user", "content": content}]


def _run_examples_for_model(
    db: Session,
    run: EvaluationRun,
    model_role: str,
    model_id: str,
    examples: list[EvaluationDatasetExample],
    device: str,
) -> str:
    from app.ml.text_generation import generate_reply, load_model_and_tokenizer

    base, trained = _resolve_model(db, model_id)
    label = f"{base.name} (Untrained)" if trained is None else f"{base.name} ({trained.adaptation_method.upper()})"
    max_new_tokens = run.generation_config.get("max_new_tokens", 256)

    model, tokenizer = load_model_and_tokenizer(base.source_ref, trained, device)
    try:
        for example in examples:
            db.refresh(run, attribute_names=["cancel_requested"])
            if run.cancel_requested:
                raise CancelledError()
            messages = _build_messages(example, run.evaluation_mode)
            try:
                t0 = time.time()
                text, token_count = generate_reply(model, tokenizer, messages, device, max_new_tokens=max_new_tokens)
                latency_ms = (time.time() - t0) * 1000
                result = EvaluationExampleResult(
                    run_id=run.id, example_key=example.example_key, model_role=model_role,
                    output_text=text, latency_ms=latency_ms, token_count=token_count,
                    retrieved_context=example.reference_context if run.evaluation_mode == "rag" else None,
                )
            except Exception as exc:  # noqa: BLE001 — one example's failure never aborts the whole run
                result = EvaluationExampleResult(
                    run_id=run.id, example_key=example.example_key, model_role=model_role,
                    error=str(exc)[:900],
                )
            db.add(result)
        db.commit()
    finally:
        del model
        if device.startswith("cuda"):
            import torch

            torch.cuda.empty_cache()
    return label


def _compute_per_example_metrics(
    db: Session, run: EvaluationRun, examples: list[EvaluationDatasetExample], results_by_key: dict
) -> None:
    examples_by_key = {e.example_key: e for e in examples}
    applicable = [m for m in registry.metrics_for_task_loaded(run.task_type) if m.name in run.enabled_metrics]

    for metric_def in applicable:
        for model_role in ("baseline", "candidate"):
            for example in examples:
                result = results_by_key.get((example.example_key, model_role))
                if result is None or result.error:
                    mv = registry.MetricValue(status=registry.STATUS_FAILED, error_detail=result.error if result else "no result")
                else:
                    kwargs = {
                        "output_text": result.output_text or "",
                        "reference_output": example.reference_output,
                        "reference_context": example.reference_context,
                        "expected_json": example.expected_json,
                        "row_metadata": example.row_metadata,
                    }
                    mv = metric_def.compute(**kwargs)
                db.add(
                    EvaluationMetricResult(
                        run_id=run.id, metric_name=metric_def.name, model_role=model_role,
                        example_key=example.example_key, value=mv.value, status=mv.status,
                        error_detail=mv.error_detail, unit=metric_def.unit, direction=metric_def.direction,
                    )
                )
    db.commit()
    return examples_by_key


def _compute_retrieval_metrics(db: Session, run: EvaluationRun, examples, results_by_key: dict) -> None:
    if run.evaluation_mode != "rag":
        return
    enabled = [name for name in retrieval_metrics.RETRIEVAL_METRIC_FUNCTIONS if name in run.enabled_metrics]
    if not enabled:
        return
    for model_role in ("baseline", "candidate"):
        for example in examples:
            result = results_by_key.get((example.example_key, model_role))
            retrieved = (result.retrieved_context if result else None) or []
            # Dataset-supplied "rag" mode context has no ranking of its own, so every passage is
            # modeled as a single top-ranked chunk for ranking-sensitive metrics (MRR, NDCG) --
            # documented in the metric reference as a known limitation of dataset-supplied context.
            chunks = [{"snippet": p} for p in retrieved]
            for metric_name in enabled:
                mv = retrieval_metrics.RETRIEVAL_METRIC_FUNCTIONS[metric_name](chunks, example.reference_context or [])
                db.add(
                    EvaluationMetricResult(
                        run_id=run.id, metric_name=metric_name, model_role=model_role,
                        example_key=example.example_key, value=mv.value, status=mv.status,
                        error_detail=mv.error_detail, unit="fraction", direction="higher_is_better",
                    )
                )
    db.commit()


def _aggregate_and_compare(db: Session, run: EvaluationRun, examples: list[EvaluationDatasetExample]) -> None:
    all_metric_names = set(run.enabled_metrics) & (
        {m.name for m in registry.metrics_for_task_loaded(run.task_type)} | set(retrieval_metrics.RETRIEVAL_METRIC_FUNCTIONS)
    )
    direction_by_metric = {m.name: m.direction for m in registry.all_metrics_loaded()}
    for name in retrieval_metrics.RETRIEVAL_METRIC_FUNCTIONS:
        direction_by_metric.setdefault(name, "higher_is_better")

    p_values: list[tuple[str, float]] = []
    comparisons: list[EvaluationComparison] = []

    for metric_name in sorted(all_metric_names):
        direction = direction_by_metric.get(metric_name, "higher_is_better")
        per_example: dict[str, dict[str, float]] = {}
        rows = db.query(EvaluationMetricResult).filter(
            EvaluationMetricResult.run_id == run.id,
            EvaluationMetricResult.metric_name == metric_name,
            EvaluationMetricResult.example_key.isnot(None),
        ).all()
        for row in rows:
            per_example.setdefault(row.example_key, {})[row.model_role] = row

        paired_baseline, paired_candidate = [], []
        for key, roles in per_example.items():
            b, c = roles.get("baseline"), roles.get("candidate")
            if b is None or c is None or b.status != registry.STATUS_CALCULATED or c.status != registry.STATUS_CALCULATED:
                continue
            paired_baseline.append(b.value)
            paired_candidate.append(c.value)

        if not paired_baseline:
            # No example had a calculated value for both models -- there is nothing to compare, but
            # the metric was explicitly enabled for this run, so it should still show up in the
            # run-level results (why it has no score), not vanish silently. Report each role's own
            # status from its own per-example rows rather than skipping the metric entirely.
            for role in ("baseline", "candidate"):
                role_rows = [r for r in rows if r.model_role == role]
                if not role_rows:
                    continue
                non_calculated = [r for r in role_rows if r.status != registry.STATUS_CALCULATED]
                if not non_calculated:
                    continue  # every row was calculated but pairing still failed (e.g. the other
                    # role had no rows at all) -- nothing meaningful to report as a placeholder
                status = Counter(r.status for r in non_calculated).most_common(1)[0][0]
                error_detail = next((r.error_detail for r in non_calculated if r.status == status and r.error_detail), None)
                db.add(
                    EvaluationMetricResult(
                        run_id=run.id, metric_name=metric_name, model_role=role, example_key=None,
                        value=None, status=status, error_detail=error_detail, unit=None, direction=direction,
                    )
                )
            continue  # no comparison row possible without paired calculated values

        is_binary = all(v in (0.0, 1.0) for v in paired_baseline + paired_candidate)
        if is_binary:
            comp = statistics.compare_binary(
                [v == 1.0 for v in paired_baseline], [v == 1.0 for v in paired_candidate]
            )
        else:
            comp = statistics.compare_continuous(paired_baseline, paired_candidate, direction)

        if comp.p_value is not None:
            p_values.append((metric_name, comp.p_value))

        comparisons.append(
            EvaluationComparison(
                run_id=run.id, metric_name=metric_name, baseline_score=comp.baseline_score,
                candidate_score=comp.candidate_score, absolute_diff=comp.absolute_diff,
                relative_pct=comp.relative_pct, n_improved=comp.n_improved, n_regressed=comp.n_regressed,
                n_tied=comp.n_tied, test_method=comp.test_method, p_value=comp.p_value,
                effect_size=comp.effect_size, ci_low=comp.ci_low, ci_high=comp.ci_high,
                sample_count=comp.sample_count, assumptions_note=comp.assumptions_note,
            )
        )

        # Also persist the aggregate (example_key=None) row per model_role -- the simple mean,
        # for display without needing to re-aggregate every per-example row client-side.
        for role, values in (("baseline", paired_baseline), ("candidate", paired_candidate)):
            db.add(
                EvaluationMetricResult(
                    run_id=run.id, metric_name=metric_name, model_role=role, example_key=None,
                    value=sum(values) / len(values) if values else None,
                    status=registry.STATUS_CALCULATED if values else registry.STATUS_INSUFFICIENT_DATA,
                    unit=None, direction=direction,
                )
            )

    corrected = statistics.holm_correction(p_values) if len(p_values) > 1 else {}
    for comp in comparisons:
        if comp.metric_name in corrected:
            comp.p_value_corrected = corrected[comp.metric_name]
        db.add(comp)

    # Classification aggregate report (precision/recall/F1/confusion matrix) -- a run-level-only
    # computation, not derivable from per-example averaging, per classification_metrics' own
    # docstring.
    if run.task_type == "classification" and "classification_correct" in run.enabled_metrics:
        _compute_classification_aggregate(db, run, examples)

    db.commit()


def _compute_classification_aggregate(db: Session, run: EvaluationRun, examples: list[EvaluationDatasetExample]) -> None:
    labels = None
    for ex in examples:
        if ex.row_metadata and ex.row_metadata.get("labels"):
            labels = ex.row_metadata["labels"]
            break
    if not labels:
        return

    results = db.query(EvaluationExampleResult).filter(EvaluationExampleResult.run_id == run.id).all()
    results_by_key = {(r.example_key, r.model_role): r for r in results}
    examples_by_key = {e.example_key: e for e in examples}

    for model_role in ("baseline", "candidate"):
        y_true, y_pred = [], []
        for key, example in examples_by_key.items():
            if not example.reference_output:
                continue
            result = results_by_key.get((key, model_role))
            if result is None or result.error:
                continue
            predicted = classification_metrics.extract_predicted_label(result.output_text or "", labels)
            y_true.append(example.reference_output)
            y_pred.append(predicted)

        if not y_true:
            continue
        report = classification_metrics.compute_classification_report(y_true, y_pred, labels)
        for name, mv in report.items():
            if name.startswith("_"):
                continue
            db.add(
                EvaluationMetricResult(
                    run_id=run.id, metric_name=f"classification_{name}", model_role=model_role, example_key=None,
                    value=mv.value, status=mv.status, error_detail=mv.error_detail, unit="fraction",
                    direction="higher_is_better",
                )
            )


def run_evaluation(db: Session, run: EvaluationRun, device: str) -> None:
    from app.services.evaluation_dataset_service import get_dataset_examples

    all_examples = get_dataset_examples(db, run.dataset_id)
    examples = [e for e in all_examples if e.task_type == run.task_type]
    sample_limit = run.generation_config.get("sample_limit")
    if sample_limit:
        examples = examples[:sample_limit]
    if not examples:
        raise ValueError(f"dataset has no examples of task_type {run.task_type!r}")

    run.sample_count = len(examples)
    db.commit()

    try:
        run.baseline_model_label = _run_examples_for_model(db, run, "baseline", run.baseline_model_id, examples, device)
        run.candidate_model_label = _run_examples_for_model(db, run, "candidate", run.candidate_model_id, examples, device)
        db.commit()
    except CancelledError:
        run.status = "cancelled"
        db.commit()
        return

    results = db.query(EvaluationExampleResult).filter(EvaluationExampleResult.run_id == run.id).all()
    results_by_key = {(r.example_key, r.model_role): r for r in results}

    _compute_per_example_metrics(db, run, examples, results_by_key)
    _compute_retrieval_metrics(db, run, examples, results_by_key)
    _aggregate_and_compare(db, run, examples)
