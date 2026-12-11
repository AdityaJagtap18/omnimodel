# OmniModel Evaluation Framework

Status: implemented and verified end-to-end on real GPU hardware (RTX 5060 Ti) as of 2026-12-11.
This document describes what was actually built, not an aspirational design. See
[EVALUATION_METRIC_REFERENCE.md](EVALUATION_METRIC_REFERENCE.md) for per-metric formulas and
[IMPLEMENTATION_ACCEPTANCE_REPORT.md](IMPLEMENTATION_ACCEPTANCE_REPORT.md) for the final
VERIFIED/PARTIAL/NOT IMPLEMENTED status table.

## Purpose

The Evaluation Lab is the part of OmniModel that turns "does my fine-tuned model actually work
better than the base model?" into a reproducible, scored, statistically-defensible answer, instead
of eyeballing a handful of chat replies. It extends (not replaces) the existing ad hoc Quick
Comparison tool: Quick Comparison stays interactive and ephemeral; Benchmark Evaluation is
dataset-driven, persisted, and comparable across runs.

## Two Experiences

- **Quick Comparison** (`/admin/comparison`, "Quick Comparison" tab): the original Phase 2.9
  feature, unchanged. One prompt, two models, side-by-side output. Not persisted beyond the single
  job result.
- **Benchmark Evaluation** (`/admin/comparison`, "Benchmark Evaluation" tab): dataset-driven,
  multi-example, persisted to the database, with paired statistical comparison and a browsable
  history.

## Architecture

The engine is deliberately not one large endpoint. Each named component lives in its own module:

| Component | File |
|---|---|
| Dataset Validator | `backend/app/evaluation/dataset_validator.py` |
| Evaluation Dataset service (upload/storage) | `backend/app/services/evaluation_dataset_service.py` |
| Evaluation Run service (config, lifecycle) | `backend/app/services/evaluation_run_service.py` |
| Metric Registry | `backend/app/evaluation/registry.py` |
| Metric Execution modules | `backend/app/evaluation/metrics/{text,extraction,classification,retrieval}_metrics.py` |
| Statistical Analysis Engine | `backend/app/evaluation/statistics.py` |
| Evaluation Orchestrator (job body) | `backend/app/evaluation/orchestrator.py` |
| RQ job entry point | `backend/app/workers/jobs/evaluation.py` |
| API | `backend/app/api/v1/evaluation.py` |
| Frontend | `frontend/src/app/features/admin/comparison/*` (Benchmark Evaluation tab) |

Evaluations run as background jobs on the existing single-GPU FIFO RQ "gpu" queue — never inside a
FastAPI request handler. This reuses the same `Job`/`Outbox` pipeline every other async feature
(fine-tuning, chat, compare) already uses, so there is exactly one dispatch mechanism in the
codebase, not two.

## Dataset Format

JSONL (one object per line) or CSV, with these fields per row:

| Field | Required | Meaning |
|---|---|---|
| `id` | no (falls back to `row-{n}`) | stable key for pairwise comparison across runs |
| `task_type` | no (falls back to the upload's `default_task_type`) | one of the 7 task types below |
| `input` | yes | the prompt/question sent to the model |
| `reference_output` | no | ground truth text; metrics that need it report `missing_ground_truth` without it, never a fabricated score |
| `reference_context` | no | list of passages (RAG mode / retrieval metrics) |
| `expected_json` | no | ground-truth structured object (extraction/classification metrics) |
| `metadata` | no | arbitrary JSON, e.g. `{"labels": [...]}` for classification |

A row that fails to parse is reported with its row number and reason but never silently drops the
rows around it — the dataset validator collects every row's issues and loads every row that *can*
be used (verified: `tests/test_evaluation_metrics.py::TestDatasetValidator`).

Supported task types: `text_generation`, `question_answering`, `summarization`,
`information_extraction`, `classification`, `structured_json_generation`,
`rag_question_answering`.

## Evaluation Modes

| Mode | Status | Behavior |
|---|---|---|
| `model_only` | implemented | No context injected; the model answers from its own parameters. |
| `rag` | implemented | The dataset row's own `reference_context` is injected verbatim into the prompt as "the closest implemented equivalent" to full RAG. |
| `generation` | implemented | Free-form generation task, no reference context. |
| `end_to_end_rag` | **refused, not implemented** | Genuine end-to-end RAG evaluation needs dataset rows tied to a real, already-indexed `Document` in this app's own retrieval pipeline (`app/services/retrieval_service.py`). A generic uploaded JSONL/CSV dataset has no way to reference one. Rather than silently degrading to `rag` mode and calling it end-to-end, `create_evaluation_run` refuses this mode outright with error code `end_to_end_rag_not_implemented` and points at `rag` mode instead. |

These four modes are never treated as interchangeable: a run's comparisons are only ever computed
between two models evaluated under the *same* mode, on the *same* dataset, at the *same*
`sample_limit`.

## Execution Sequence (Part 10 compliance)

Verified in `app/evaluation/orchestrator.py::_run_examples_for_model` and confirmed live on the
RTX 5060 Ti: the baseline model is loaded once, every sampled example is generated against it in a
loop, the model is released and `torch.cuda.empty_cache()` is called, then the same sequence
repeats for the candidate model. The two models are never loaded into GPU memory at the same time.
One example's generation failure is caught and recorded on that example alone
(`EvaluationExampleResult.error`); it does not abort the run. A run's `cancel_requested` flag is
checked before each example so a cancel request takes effect promptly instead of only at job start.

## Statistical Comparison

Implemented in `app/evaluation/statistics.py`, verified against hand-computed fixtures in
`tests/test_evaluation_metrics.py::TestPairedStatistics`:

- **Continuous metrics** (ROUGE, BLEU, token-F1, semantic similarity, ...): paired bootstrap
  confidence interval (2000 resamples, fixed seed) + Wilcoxon signed-rank test.
- **Binary metrics** (exact_match, classification_correct): McNemar's exact test (via
  `scipy.stats.binomtest` on the discordant pair count — mathematically identical to exact
  McNemar) + a bootstrap CI on the raw per-example difference.
- **Multiple-comparison correction**: Holm–Bonferroni step-down, applied across every metric's
  p-value in a single run when more than one metric is enabled.
- **Minimum sample guard**: fewer than 5 paired examples (or zero variance in the paired
  differences) skips the significance test entirely and persists `test_method=null` with an
  explicit `assumptions_note` — never a fabricated p-value. This is the normal result on a small
  smoke-test dataset; it is not an error.
- **Relative-percentage guard**: `relative_pct` is left `null`, never computed, when the baseline
  score is exactly 0 (a non-zero/zero division would be a misleading percentage).
- Every comparison persists `n_improved` / `n_regressed` / `n_tied` on the *paired* per-example
  values, not just the two aggregate means, so "the average went up" is never confused with "every
  example got better."

## Known, Disclosed Limitations

- No DoRA/rsLoRA adapter support in evaluation (matches the fine-tuning side's existing scope).
- Retrieval metrics (`recall@k`, `precision@k`, `MRR`, `NDCG@k`) use substring-containment
  relevance matching against the dataset's own `reference_context`, not a ranked, pre-scored
  index — see [EVALUATION_METRIC_REFERENCE.md](EVALUATION_METRIC_REFERENCE.md) for why.
- Generation-side RAG metrics (faithfulness, answer relevance, citation precision/recall) are not
  implemented — they need a labeled-claims dataset or a trusted LLM-judge this app does not have.
- BERTScore, all safety/toxicity/PII detectors, and all probability-dependent classification
  metrics (ROC-AUC, PR-AUC, log loss, Brier score) are explicitly NOT implemented; see
  [EVALUATION_METRIC_REFERENCE.md](EVALUATION_METRIC_REFERENCE.md) for the reasoning behind each.
- The confusion matrix computed by the classification aggregate report is not yet persisted to any
  table/column (it is computed, used to populate the scalar classification metrics, then
  discarded) — a known gap to close before a confusion-matrix visualization can be built.
