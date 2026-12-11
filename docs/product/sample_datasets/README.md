# Sample Evaluation Datasets

Four small, real example datasets — one per supported Evaluation Lab task type — in the exact
JSONL format the platform's dataset upload endpoint (`POST /api/v1/evaluation/datasets`) expects.
These are the same fixtures used to live-verify the Evaluation Lab end-to-end on real GPU hardware
during development (see [`../IMPLEMENTATION_ACCEPTANCE_REPORT.md`](../IMPLEMENTATION_ACCEPTANCE_REPORT.md)
for the actual results each one produced).

| File | Task type | What it needs |
|---|---|---|
| `question_answering.jsonl` | `question_answering` | `input`, `reference_output` |
| `information_extraction.jsonl` | `information_extraction` | `input`, `expected_json` |
| `classification.jsonl` | `classification` | `input`, `reference_output`, `metadata.labels` |
| `rag_question_answering.jsonl` | `rag_question_answering` (mode `rag`) | `input`, `reference_output`, `reference_context` (list of passages) |

Every row also carries an `id`, used as the example's stable key across baseline/candidate runs.
See [`../OMNIMODEL_EVALUATION_FRAMEWORK.md`](../OMNIMODEL_EVALUATION_FRAMEWORK.md) for the full
dataset schema, every supported task type and evaluation mode, and
[`../EVALUATION_METRIC_REFERENCE.md`](../EVALUATION_METRIC_REFERENCE.md) for what each enabled
metric computes from these fields.

To try one: upload it as a new Evaluation Dataset in the Evaluation Lab (Admin → Model Comparison
→ Benchmark Evaluation tab), pick the matching task type, select a baseline and candidate model,
enable a few metrics, and launch a run.
