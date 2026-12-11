"""Evaluation dataset validation (framework spec §5.1). Validates a JSONL or CSV file row-by-row
before any evaluation run can reference it, and reports every problem found rather than failing on
the first one -- so a user uploading a 500-row file with 3 bad rows sees all 3 at once.
"""

import csv
import io
import json
from dataclasses import dataclass, field

TASK_TYPES = {
    "text_generation",
    "question_answering",
    "summarization",
    "information_extraction",
    "classification",
    "structured_json_generation",
    "rag_question_answering",
}

REQUIRED_FIELDS_BY_TASK = {
    # task_type -> fields a *useful* row should have, beyond the universal `input`. Not enforced
    # as hard errors (a row missing its ground truth is still loadable -- it will just report
    # "missing_ground_truth" for every metric that needs one), except where noted.
    "information_extraction": ("expected_json",),
    "structured_json_generation": ("expected_json",),
    "classification": ("reference_output",),
    "summarization": ("reference_output",),
    "question_answering": ("reference_output",),
    "rag_question_answering": ("reference_output", "reference_context"),
    "text_generation": (),
}


@dataclass
class ValidationIssue:
    row_index: int
    field: str | None
    message: str


@dataclass
class ValidationResult:
    valid: bool
    row_count: int
    task_types: list[str]
    examples: list[dict] = field(default_factory=list)  # ready to persist as EvaluationDatasetExample rows
    issues: list[ValidationIssue] = field(default_factory=list)


def _parse_jsonl(raw: bytes) -> list[dict]:
    rows = []
    text = raw.decode("utf-8-sig")
    for line_no, line in enumerate(text.splitlines(), start=1):
        line = line.strip()
        if not line:
            continue
        try:
            rows.append((line_no, json.loads(line)))
        except (ValueError, TypeError) as exc:
            rows.append((line_no, {"__parse_error__": str(exc)}))
    return rows


def _parse_csv(raw: bytes) -> list[dict]:
    text = raw.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    rows = []
    for line_no, row in enumerate(reader, start=2):  # header is line 1
        parsed = dict(row)
        for json_field in ("expected_json", "reference_context", "metadata"):
            if parsed.get(json_field):
                try:
                    parsed[json_field] = json.loads(parsed[json_field])
                except (ValueError, TypeError):
                    pass  # left as a raw string; validated per-row below
        rows.append((line_no, parsed))
    return rows


def validate_dataset(file_bytes: bytes, file_format: str, default_task_type: str | None) -> ValidationResult:
    """`default_task_type` applies to any row that doesn't specify its own `task_type` field --
    the framework spec allows a dataset to mix task types per row, but most real uploads will be
    single-task and this avoids forcing the user to repeat it on every line."""
    if file_format not in ("jsonl", "csv"):
        return ValidationResult(
            valid=False, row_count=0, task_types=[],
            issues=[ValidationIssue(0, None, f"unsupported format: {file_format}")],
        )

    try:
        raw_rows = _parse_jsonl(file_bytes) if file_format == "jsonl" else _parse_csv(file_bytes)
    except Exception as exc:  # noqa: BLE001
        return ValidationResult(
            valid=False, row_count=0, task_types=[],
            issues=[ValidationIssue(0, None, f"could not read file as {file_format}: {exc}")],
        )

    if not raw_rows:
        return ValidationResult(valid=False, row_count=0, task_types=[], issues=[ValidationIssue(0, None, "file has no data rows")])

    issues: list[ValidationIssue] = []
    examples: list[dict] = []
    task_types_seen: set[str] = set()

    for row_index, (line_no, row) in enumerate(raw_rows):
        if "__parse_error__" in row:
            issues.append(ValidationIssue(line_no, None, f"invalid JSON: {row['__parse_error__']}"))
            continue
        if not isinstance(row, dict):
            issues.append(ValidationIssue(line_no, None, "row is not a JSON object"))
            continue

        task_type = row.get("task_type") or default_task_type
        if not task_type:
            issues.append(ValidationIssue(line_no, "task_type", "no task_type on the row and no default was given"))
            continue
        if task_type not in TASK_TYPES:
            issues.append(ValidationIssue(line_no, "task_type", f"unknown task_type: {task_type!r}"))
            continue

        input_text = row.get("input")
        if not input_text or not str(input_text).strip():
            issues.append(ValidationIssue(line_no, "input", "missing or empty required field: input"))
            continue

        expected_json = row.get("expected_json")
        if expected_json is not None and not isinstance(expected_json, dict):
            issues.append(ValidationIssue(line_no, "expected_json", "expected_json must be a JSON object"))
            expected_json = None

        reference_context = row.get("reference_context")
        if reference_context is not None and not isinstance(reference_context, list):
            reference_context = [str(reference_context)]

        row_metadata = row.get("metadata")
        if row_metadata is not None and not isinstance(row_metadata, dict):
            row_metadata = None

        task_types_seen.add(task_type)
        examples.append(
            {
                "example_key": str(row.get("id") or f"row-{row_index}"),
                "row_index": row_index,
                "task_type": task_type,
                "input": str(input_text),
                "reference_output": str(row["reference_output"]) if row.get("reference_output") not in (None, "") else None,
                "reference_context": reference_context,
                "expected_json": expected_json,
                "row_metadata": row_metadata,
            }
        )

    valid = len(examples) > 0  # a file with *some* good rows is usable; every bad row is still reported
    return ValidationResult(valid=valid, row_count=len(raw_rows), task_types=sorted(task_types_seen), examples=examples, issues=issues)
