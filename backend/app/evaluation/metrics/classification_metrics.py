"""Classification metrics (framework spec §6.4).

Unlike the other metric modules, classification metrics are mostly *aggregate-only*: macro/micro/
weighted F1 and a confusion matrix are properties of the whole label set, not of one example, so
they cannot be computed (or meaningfully averaged) per example. `compute_classification_report`
is called once per run by the orchestrator, after every example's predicted label is known -- it is
not registered as a per-example MetricDefinition the way the other modules' metrics are.

Per the framework spec: probability-dependent metrics (ROC-AUC, PR-AUC, log loss, Brier score) are
**not implemented**. This application's chat/compare inference path returns generated text, never a
calibrated class probability distribution, and deriving one from generated text would be a
fabrication the spec explicitly forbids ("Do not derive probability metrics from generated text
labels."). See docs/product/EVALUATION_METRIC_REFERENCE.md for this noted as NOT IMPLEMENTED.
"""

from app.evaluation.registry import (
    STATUS_CALCULATED,
    STATUS_FAILED,
    STATUS_MISSING_GROUND_TRUTH,
    MetricDefinition,
    MetricValue,
    register,
)


def extract_predicted_label(output_text: str, labels: list[str]) -> str | None:
    """Matches the model's free-text output to one of the known class labels. Tries an exact
    normalized match first, then a substring containment match (the model often answers in a full
    sentence, e.g. "The category is Invoice."). Returns None, never a guessed label, if nothing
    matches -- an unmatched output is a real, visible failure (see STATUS_CALCULATED value 0.0
    accounting in `_compute_predicted_correct`), not silently coerced into a class."""
    normalized_output = output_text.strip().lower()
    normalized_labels = {label.strip().lower(): label for label in labels}
    if normalized_output in normalized_labels:
        return normalized_labels[normalized_output]
    matches = [original for norm, original in normalized_labels.items() if norm in normalized_output]
    if len(matches) == 1:
        return matches[0]
    return None


def _compute_predicted_correct(output_text: str, reference_output: str | None, row_metadata: dict | None, **_) -> MetricValue:
    if not reference_output:
        return MetricValue(status=STATUS_MISSING_GROUND_TRUTH)
    labels = (row_metadata or {}).get("labels")
    if not labels or not isinstance(labels, list):
        return MetricValue(status=STATUS_MISSING_GROUND_TRUTH, error_detail="row_metadata.labels not provided")
    try:
        predicted = extract_predicted_label(output_text, labels)
        correct = 1.0 if predicted is not None and predicted.strip().lower() == reference_output.strip().lower() else 0.0
        return MetricValue(status=STATUS_CALCULATED, value=correct)
    except Exception as exc:  # noqa: BLE001
        return MetricValue(status=STATUS_FAILED, error_detail=str(exc)[:500])


register(
    MetricDefinition(
        name="classification_correct",
        description="1.0 if the model's free-text output was matched to the correct class label, "
        "else 0.0. The per-example building block for accuracy; see the run-level classification "
        "report for precision/recall/F1/confusion matrix, which cannot be computed per-example.",
        category="classification",
        task_types=("classification",),
        required_inputs=("reference_output",),
        direction="higher_is_better",
        unit="fraction",
        compute=_compute_predicted_correct,
    )
)


def compute_classification_report(y_true: list[str], y_pred: list[str | None], labels: list[str]) -> dict[str, MetricValue]:
    """Run-level only. `y_pred` entries may be None (the model's output didn't match any known
    label) -- these count as wrong for every label, never silently dropped from the sample."""
    if len(y_true) < 2:
        insufficient = MetricValue(status="insufficient_data", error_detail="fewer than 2 labeled examples")
        return {name: insufficient for name in (
            "accuracy", "balanced_accuracy", "precision_macro", "recall_macro", "f1_macro",
            "precision_micro", "recall_micro", "f1_micro", "precision_weighted", "recall_weighted",
            "f1_weighted", "matthews_corrcoef", "cohens_kappa",
        )}

    try:
        from sklearn.metrics import (
            accuracy_score,
            balanced_accuracy_score,
            cohen_kappa_score,
            confusion_matrix,
            matthews_corrcoef,
            precision_recall_fscore_support,
        )
    except Exception as exc:  # noqa: BLE001
        failed = MetricValue(status=STATUS_FAILED, error_detail=f"scikit-learn unavailable: {exc}"[:500])
        return {name: failed for name in (
            "accuracy", "balanced_accuracy", "precision_macro", "recall_macro", "f1_macro",
            "precision_micro", "recall_micro", "f1_micro", "precision_weighted", "recall_weighted",
            "f1_weighted", "matthews_corrcoef", "cohens_kappa",
        )}

    # An unmatched (None) prediction is a distinct, guaranteed-wrong label -- it must count against
    # the model, never be excluded from the sample (that would inflate scores by discarding failures).
    # UNMATCHED is only added to the label set actually scored when it occurs at least once: always
    # including it would add a phantom always-zero class to every run, diluting macro-averaged
    # precision/recall/F1 even when every prediction matched a real label.
    UNMATCHED = "__unmatched__"
    y_pred_clean = [p if p is not None else UNMATCHED for p in y_pred]
    all_labels = sorted(set(labels) | ({UNMATCHED} if UNMATCHED in y_pred_clean else set()))

    result: dict[str, MetricValue] = {}
    try:
        result["accuracy"] = MetricValue(status=STATUS_CALCULATED, value=float(accuracy_score(y_true, y_pred_clean)))
        result["balanced_accuracy"] = MetricValue(
            status=STATUS_CALCULATED, value=float(balanced_accuracy_score(y_true, y_pred_clean))
        )
        for average in ("macro", "micro", "weighted"):
            precision, recall, f1, _ = precision_recall_fscore_support(
                y_true, y_pred_clean, labels=all_labels, average=average, zero_division=0
            )
            result[f"precision_{average}"] = MetricValue(status=STATUS_CALCULATED, value=float(precision))
            result[f"recall_{average}"] = MetricValue(status=STATUS_CALCULATED, value=float(recall))
            result[f"f1_{average}"] = MetricValue(status=STATUS_CALCULATED, value=float(f1))
        n_classes = len(set(y_true))
        if n_classes == 2:
            result["matthews_corrcoef"] = MetricValue(
                status=STATUS_CALCULATED, value=float(matthews_corrcoef(y_true, y_pred_clean))
            )
        else:
            result["matthews_corrcoef"] = MetricValue(
                status="not_applicable", error_detail="MCC as implemented here is for binary classification"
            )
        result["cohens_kappa"] = MetricValue(status=STATUS_CALCULATED, value=float(cohen_kappa_score(y_true, y_pred_clean)))
        result["_confusion_matrix"] = confusion_matrix(y_true, y_pred_clean, labels=all_labels).tolist()
        result["_confusion_matrix_labels"] = all_labels
    except Exception as exc:  # noqa: BLE001
        failed = MetricValue(status=STATUS_FAILED, error_detail=str(exc)[:500])
        for name in (
            "accuracy", "balanced_accuracy", "precision_macro", "recall_macro", "f1_macro",
            "precision_micro", "recall_micro", "f1_micro", "precision_weighted", "recall_weighted",
            "f1_weighted", "matthews_corrcoef", "cohens_kappa",
        ):
            result.setdefault(name, failed)
    return result
