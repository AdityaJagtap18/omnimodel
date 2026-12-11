"""Information extraction / structured output metrics (framework spec §6.3, §6.6).

`expected_json` on the dataset example is the ground truth. Field comparison recurses into nested
objects. Normalization (case, whitespace, numeric formatting) is applied before comparison, but
only in ways that don't erase a real difference -- e.g. "42" vs "42.0" are treated as equal
numbers, but "42" vs "43" are not.
"""

import json
import re

from app.evaluation.registry import (
    STATUS_CALCULATED,
    STATUS_FAILED,
    STATUS_MISSING_GROUND_TRUTH,
    MetricDefinition,
    MetricValue,
    register,
)

_WHITESPACE = re.compile(r"\s+")


def _try_parse_json(text: str):
    """Extracts the first top-level JSON value from `text`, tolerating markdown code fences and
    surrounding prose (a real model rarely emits bare JSON with nothing else)."""
    text = text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\}|\[.*?\])\s*```", text, re.DOTALL)
    candidates = [fence_match.group(1)] if fence_match else []
    candidates.append(text)
    brace_match = re.search(r"(\{.*\}|\[.*\])", text, re.DOTALL)
    if brace_match:
        candidates.append(brace_match.group(1))
    for candidate in candidates:
        try:
            return json.loads(candidate)
        except (ValueError, TypeError):
            continue
    return None


def _normalize_value(v):
    if isinstance(v, str):
        s = _WHITESPACE.sub(" ", v.strip().lower())
        try:
            return float(s.replace(",", "").replace("$", ""))
        except ValueError:
            return s
    return v


def _values_equal(a, b) -> bool:
    na, nb = _normalize_value(a), _normalize_value(b)
    if isinstance(na, float) and isinstance(nb, float):
        return abs(na - nb) < 1e-6
    return na == nb


# ---------------------------------------------------------------------------
# JSON Validity / JSON Schema Validity
# ---------------------------------------------------------------------------
def _compute_json_validity(output_text: str, **_) -> MetricValue:
    parsed = _try_parse_json(output_text)
    return MetricValue(status=STATUS_CALCULATED, value=1.0 if parsed is not None else 0.0)


register(
    MetricDefinition(
        name="json_validity",
        description="1.0 if any JSON object/array can be parsed out of the output (tolerating "
        "markdown fences and surrounding prose), else 0.0. Does not check the JSON's shape or content.",
        category="structured",
        task_types=("structured_json_generation", "information_extraction"),
        required_inputs=(),
        direction="higher_is_better",
        unit="fraction",
        compute=_compute_json_validity,
    )
)


def _schema_keys(expected_json: dict) -> set:
    return set(expected_json.keys()) if isinstance(expected_json, dict) else set()


def _compute_json_schema_validity(output_text: str, expected_json: dict | None, **_) -> MetricValue:
    if not expected_json or not isinstance(expected_json, dict):
        return MetricValue(status=STATUS_MISSING_GROUND_TRUTH)
    parsed = _try_parse_json(output_text)
    if not isinstance(parsed, dict):
        return MetricValue(status=STATUS_CALCULATED, value=0.0)
    expected_keys = _schema_keys(expected_json)
    if not expected_keys:
        return MetricValue(status=STATUS_MISSING_GROUND_TRUTH, error_detail="expected_json has no fields")
    present = sum(1 for k in expected_keys if k in parsed)
    return MetricValue(status=STATUS_CALCULATED, value=present / len(expected_keys))


register(
    MetricDefinition(
        name="json_schema_validity",
        description="Fraction of the expected top-level fields that are present in the parsed "
        "output's JSON object, regardless of value correctness (that's field_f1, below).",
        category="structured",
        task_types=("structured_json_generation", "information_extraction"),
        required_inputs=("expected_json",),
        direction="higher_is_better",
        unit="fraction",
        compute=_compute_json_schema_validity,
    )
)


# ---------------------------------------------------------------------------
# Field-level Precision / Recall / F1 (recursive, for nested objects)
# ---------------------------------------------------------------------------
def _flatten(obj, prefix: str = "") -> dict:
    """Flattens a nested dict into {"a.b.c": value} pairs so nested objects are compared
    field-by-field, per the framework spec's explicit requirement."""
    flat = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            key = f"{prefix}.{k}" if prefix else str(k)
            flat.update(_flatten(v, key))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            flat.update(_flatten(v, f"{prefix}[{i}]"))
    else:
        flat[prefix] = obj
    return flat


def _field_prf(parsed: dict, expected: dict) -> tuple[float, float, float, int, int]:
    flat_expected = _flatten(expected)
    flat_parsed = _flatten(parsed) if isinstance(parsed, dict) else {}
    correct = sum(1 for k, v in flat_expected.items() if k in flat_parsed and _values_equal(flat_parsed[k], v))
    extra = sum(1 for k in flat_parsed if k not in flat_expected)
    precision = correct / len(flat_parsed) if flat_parsed else 0.0
    recall = correct / len(flat_expected) if flat_expected else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0
    return precision, recall, f1, len(flat_expected) - correct, extra


def _make_field_metric(which: str):
    def _compute(output_text: str, expected_json: dict | None, **_) -> MetricValue:
        if not expected_json or not isinstance(expected_json, dict):
            return MetricValue(status=STATUS_MISSING_GROUND_TRUTH)
        try:
            parsed = _try_parse_json(output_text)
            if parsed is None:
                return MetricValue(status=STATUS_CALCULATED, value=0.0)
            precision, recall, f1, missing, extra = _field_prf(parsed, expected_json)
            value = {"precision": precision, "recall": recall, "f1": f1}[which]
            return MetricValue(status=STATUS_CALCULATED, value=value)
        except Exception as exc:  # noqa: BLE001
            return MetricValue(status=STATUS_FAILED, error_detail=str(exc)[:500])

    return _compute


register(
    MetricDefinition(
        name="field_precision",
        description="Of the fields the output's JSON actually contains, the fraction whose value "
        "matches the expected value (recursing into nested objects/arrays).",
        category="extraction",
        task_types=("information_extraction",),
        required_inputs=("expected_json",),
        direction="higher_is_better",
        unit="fraction",
        compute=_make_field_metric("precision"),
    )
)
register(
    MetricDefinition(
        name="field_recall",
        description="Of the expected fields, the fraction correctly recovered with a matching value.",
        category="extraction",
        task_types=("information_extraction",),
        required_inputs=("expected_json",),
        direction="higher_is_better",
        unit="fraction",
        compute=_make_field_metric("recall"),
    )
)
register(
    MetricDefinition(
        name="field_f1",
        description="Harmonic mean of field_precision and field_recall -- the primary structured-"
        "extraction quality metric.",
        category="extraction",
        task_types=("information_extraction",),
        required_inputs=("expected_json",),
        direction="higher_is_better",
        unit="fraction",
        compute=_make_field_metric("f1"),
    )
)


def _compute_missing_field_rate(output_text: str, expected_json: dict | None, **_) -> MetricValue:
    if not expected_json or not isinstance(expected_json, dict):
        return MetricValue(status=STATUS_MISSING_GROUND_TRUTH)
    try:
        parsed = _try_parse_json(output_text)
        flat_expected = _flatten(expected_json)
        if not flat_expected:
            return MetricValue(status=STATUS_MISSING_GROUND_TRUTH, error_detail="expected_json has no fields")
        flat_parsed = _flatten(parsed) if isinstance(parsed, dict) else {}
        missing = sum(1 for k in flat_expected if k not in flat_parsed)
        return MetricValue(status=STATUS_CALCULATED, value=missing / len(flat_expected))
    except Exception as exc:  # noqa: BLE001
        return MetricValue(status=STATUS_FAILED, error_detail=str(exc)[:500])


register(
    MetricDefinition(
        name="missing_field_rate",
        description="Fraction of expected fields that are entirely absent from the parsed output "
        "(as opposed to present but wrong -- see field_precision for that).",
        category="extraction",
        task_types=("information_extraction",),
        required_inputs=("expected_json",),
        direction="lower_is_better",
        unit="fraction",
        compute=_compute_missing_field_rate,
    )
)


def _compute_extra_field_rate(output_text: str, expected_json: dict | None, **_) -> MetricValue:
    if not expected_json or not isinstance(expected_json, dict):
        return MetricValue(status=STATUS_MISSING_GROUND_TRUTH)
    try:
        parsed = _try_parse_json(output_text)
        if not isinstance(parsed, dict):
            return MetricValue(status=STATUS_CALCULATED, value=0.0)
        flat_expected = _flatten(expected_json)
        flat_parsed = _flatten(parsed)
        if not flat_parsed:
            return MetricValue(status=STATUS_CALCULATED, value=0.0)
        extra = sum(1 for k in flat_parsed if k not in flat_expected)
        return MetricValue(status=STATUS_CALCULATED, value=extra / len(flat_parsed))
    except Exception as exc:  # noqa: BLE001
        return MetricValue(status=STATUS_FAILED, error_detail=str(exc)[:500])


register(
    MetricDefinition(
        name="extra_field_rate",
        description="Fraction of the output's JSON fields that were not in the expected schema at all "
        "(hallucinated fields).",
        category="extraction",
        task_types=("information_extraction",),
        required_inputs=("expected_json",),
        direction="lower_is_better",
        unit="fraction",
        compute=_compute_extra_field_rate,
    )
)
