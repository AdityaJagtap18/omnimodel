# Implementation Acceptance Report — OmniModel Rebrand + Evaluation Lab

Date: 2026-12-11. Scope: the single user authorization ("Go ahead") covering product rebranding
and a scoped Evaluation Lab build (metric set narrowed to what's genuinely computable on this
stack; safety/toxicity/probability-calibration metrics explicitly deferred, as proposed and
approved before this work began).

## Summary

**Rebranding** (DocuTune → OmniModel) is complete and verified live in the browser across login,
sidebar, admin pages, and the FastAPI app title, with the live MLflow experiment renamed in place
(provenance preserved — same `experiment_id`, all 12 historical runs intact) and infra identifiers
(Postgres db/user/password, Docker image name) deliberately left unrenamed. Full detail:
[REBRANDING_MIGRATION.md](REBRANDING_MIGRATION.md).

**Evaluation Lab backend** is implemented and verified end-to-end on real GPU hardware: a
3-example dataset was uploaded, a baseline-vs-LoRA-candidate run was created, dispatched through
the real RQ "gpu" queue, executed with two genuinely separate model loads (confirmed by distinct
per-example latencies), scored with 5 real metrics (`exact_match`, `token_f1`, `rouge1_f1`,
`bleu`, `semantic_similarity`), and persisted — all visible in both the raw API response and the
live Angular UI. 29 new deterministic metric/statistics tests pass, plus all 103 pre-existing
backend tests (132/132 total). See the status table below for exactly what is and isn't covered.

**Evaluation Lab frontend** (Benchmark Evaluation tab inside `/admin/comparison`) is implemented:
dataset upload, run-creation form with live metric filtering by task type, run history, a results
dashboard with metric cards and a comparison table, and a per-example results viewer — verified
live in the browser against the real run above. The full Part 8 UI spec (6-step modal wizard,
radar/confusion-matrix charts, CSV/JSON export, reproduce-from-history) was **not** fully built;
see the table below for what was scoped down and why.

## Bugs Found and Fixed During This Work (disclosed, not hidden)

1. **Classification macro-average dilution bug**: `compute_classification_report` always added a
   synthetic `__unmatched__` class to the scored label set, even when zero predictions were
   actually unmatched — diluting macro-averaged precision/recall/F1 with a phantom always-zero
   class. Caught by `TestClassificationReport::test_accuracy_and_confusion_matrix_hand_computed`
   failing against a hand-computed expectation. Fixed: `__unmatched__` is now only added when it
   actually occurs in at least one prediction.
2. **Wrong test expectation, not a code bug**: an early `token_f1` test's hand-computed
   expectation didn't account for the metric's own SQuAD-style article-stripping normalization.
   The code was correct; the test's arithmetic was fixed to match.
3. **Pydantic response schema was returning snake_case, not the app's camelCase convention**: the
   new `app/schemas/evaluation.py` initially subclassed plain `pydantic.BaseModel` instead of this
   codebase's shared `CamelModel` (`app/schemas/common.py`), so the API would have served
   `dataset_id` instead of `datasetId` — inconsistent with every other endpoint and incompatible
   with the already-written frontend TypeScript interfaces. Caught before any frontend testing, by
   re-checking the schema file against the codebase's existing convention; fixed before the first
   browser test.
4. **FastAPI query-parameter name mismatch**: the frontend sent `?taskType=...` but the
   `/evaluation/metrics` route's plain function parameter is literally named `task_type` (FastAPI
   only camelCase-aliases Pydantic body/response fields, not bare query parameters) — so the
   metric filter was silently ignored and the UI showed all 23 registered metrics regardless of
   task type. Caught live in the browser (saw `classification_correct` offered for a
   `question_answering` task) rather than assumed correct from a successful build. Fixed by
   sending the literal `task_type`/`default_task_type` parameter names the backend actually
   expects.
5. **Alembic autogenerate nearly dropped a live, unrelated HNSW pgvector index**
   (`ix_document_chunks_embedding_hnsw`) because that index was created out-of-band via raw SQL and
   doesn't match anything in the SQLAlchemy models Alembic diffs against. Caught by reading the
   generated migration file before applying it; manually removed the unrelated drop/recreate pair
   before running `alembic upgrade head`; verified post-migration the index still exists.
6. **Dockerfile.worker-gpu doesn't install the whole `requirements.txt`** — it greps specific
   package names out of it, so `rouge-score`/`sacrebleu` added there were silently never installed
   in the GPU worker container running the evaluation job. Caught when a real run's `rouge1_f1`
   and `bleu` metrics came back with explicit `status=failed, error_detail="No module named
   'rouge_score'"` (the non-fabrication design worked exactly as intended — it reported the real
   failure instead of a fake zero) rather than silently succeeding. Fixed by adding both packages
   directly to `requirements-gpu.txt`.
7. **`scikit-learn==1.10.0`/`scipy==1.18.1` pins from `requirements.txt` don't resolve on the GPU
   container's Python 3.11** (1.10.0 requires Python ≥3.12; the Windows host venv happens to run
   3.13). Caught by the next rebuild failing with a clear "no matching distribution" pip error
   before being deployed. Fixed by not pinning scikit-learn/scipy in `requirements-gpu.txt` at
   all — the container already carries compatible versions (1.9.1/1.17.1) transitively via
   `sentence-transformers`, which the test suite's fixtures (McNemar, Wilcoxon, Holm, confusion
   matrix) confirm is new enough for everything this codebase uses.
8. **A pre-existing test (`test_settings_persist_and_write_exactly_one_audit_row`) hardcoded the
   old default platform name** (`"DocuTune"`) as its expected fresh-row value. This was an
   expected, correct consequence of the rebrand (the SQLAlchemy column default genuinely changed),
   not a regression — fixed by updating the test's two assertions to `"OmniModel"`.

## Status Table

| Area | Status | Evidence |
|---|---|---|
| Product rebranding | VERIFIED | Live browser check of login/sidebar/admin pages; `npx tsc --noEmit` clean; MLflow experiment rename confirmed via `GET /api/2.0/mlflow/experiments/get` showing identical `creation_time`. |
| Model Hub | VERIFIED (renamed only) | Page renamed and loads real data (2 registered models) live; no new lineage fields were added this phase (see [MODEL_LIFECYCLE.md](MODEL_LIFECYCLE.md)). |
| Model lifecycle tracking | PARTIAL | Existing `TrainedModel` fields (base model, adaptation method, experiment ID) are real and already linked; no new lineage schema was added this phase. |
| Evaluation datasets | VERIFIED | Real JSONL upload via API, validated (3/3 rows), persisted, visible in the live run-creation dropdown in the browser. CSV format and malformed-row handling verified by `TestDatasetValidator`, not by a live CSV upload. |
| Metric registry | VERIFIED | 18 per-example metrics + 1 run-level classification report + 5 retrieval functions registered; `metrics_for_task_loaded` filtering bug (query param mismatch) found and fixed; correct per-task filtering confirmed live in the browser. |
| Reference-based metrics | VERIFIED | `exact_match`, `token_f1`, `rouge1_f1`, `bleu`, `semantic_similarity` all returned real, non-fabricated values from one real end-to-end GPU run (EVAL-004); all 5 further verified against hand-computed fixtures in `tests/test_evaluation_metrics.py`. |
| Extraction/classification metrics | VERIFIED — both run live on GPU | A real `information_extraction` run (EVAL-005, 3 real invoice-style examples, both models on the GPU) produced `json_validity=1.0`, `json_schema_validity=1.0`, `field_precision=field_recall=field_f1=0.667`, `missing_field_rate=extra_field_rate=0.0` on both baseline and candidate — all `status=calculated`. Per-example inspection explained the exact 0.667: the model consistently included the literal "Invoice for " prefix inside the `name` field (e.g. `"Invoice for Acme Corp"` instead of `"Acme Corp"`) while `total` and `date` extracted correctly, a genuine 2-of-3 field miss, not a scoring bug. The run also exercised the markdown-fence-tolerant JSON parser on real model output (the candidate model wrapped its answer in a ```json fence, the baseline did not; both were parsed and scored identically), confirming `_try_parse_json`'s fence-stripping on live output, not just a synthetic fixture. A real `classification` run (EVAL-007, 5 real support-ticket-style examples, 3-class label set) produced `classification_correct=1.0` and a full run-level classification report (macro/micro/weighted precision/recall/F1 all 1.0, Cohen's kappa 1.0) on both models, verified against the real per-example output text (`billing`/`support`/`spam`, matching every reference label). `classification_matthews_corrcoef` correctly returned `status=not_applicable` ("MCC as implemented here is for binary classification") for this 3-class run rather than fabricating a value — the non-fabrication guard working on live data, not just a unit-test fixture. The comparison also exercised a second never-fabricate statistics path: with 5 paired examples but zero discordant pairs (both models agreed on every example), McNemar correctly reported `testMethod=null` with `"no discordant pairs...McNemar is undefined"` instead of a fabricated p-value — a different guard than the earlier "fewer than 5 examples" case. |
| RAG evaluation | VERIFIED (`rag` mode); `end_to_end_rag` remains refused by design | A real `rag_question_answering` run (EVAL-006, 3 real policy-QA examples with dataset-supplied context) ran on both models with context genuinely injected into the prompt. Results showed `exact_match=0.333` (only one of three answers matched the reference's exact wording) alongside `rouge1_f1=0.622` and `semantic_similarity=0.855` — correctly crediting the other two answers as substantively correct but more verbose than the reference, a live demonstration of why the framework never scores from one metric alone. All 5 retrieval metrics (`recall_at_5`, `precision_at_5`, `hit_rate_at_5`, `mrr`, `ndcg_at_5`) computed `1.0`, consistent with the documented limitation that a single unranked context passage trivially satisfies them. `end_to_end_rag` mode is explicitly refused, not implemented — by design, not oversight. |
| Performance metrics | VERIFIED | Real `latency_ms`/`token_count` captured per example in the live run (e.g. baseline q1: 843ms/2 tokens; candidate q1: 201ms/2 tokens — genuinely different numbers from two separate inference passes, not a cached/duplicated result). |
| Statistical testing | VERIFIED — including a live non-null significance result | McNemar/Wilcoxon/Holm all verified against hand-computed fixtures. Three distinct live-run paths are now confirmed: (1) a 3-example run correctly reports `test_method=null` with `"fewer than 5 paired examples"`; (2) a 5-example classification run with zero discordant pairs correctly reports `test_method=null` with `"no discordant pairs...McNemar is undefined"`; (3) a 6-example `information_extraction` run (EVAL-008) pairing the base model against `qwen2.5-1.5b-instruct-exp-011` (a full fine-tune specialized for extraction-json, deliberately chosen over the earlier tiny "regression-check" LoRA to make a real behavioral difference likely) produced genuine disagreement — the candidate correctly stripped a quantity prefix the baseline left in (`field_f1` 0.5→1.0, improved) but also regressed on one example, writing `"Over two hundred"` instead of normalizing to `200` (`field_f1` 1.0→0.667, regressed) — and the comparison engine correctly ran `wilcoxon_signed_rank`, returning a real (non-fabricated) `p_value=1.0`, correctly non-significant given the small, mixed-direction, partially-cancelling effect (1 improved, 1 regressed, 4 tied). This also confirmed a second honest-non-fabrication behavior: `exact_match`/`token_f1` were enabled on a dataset that only supplies `expected_json` (not `reference_output`), so every per-example result correctly came back `status=missing_ground_truth`, and the orchestrator correctly omitted any run-level aggregate/comparison row for those two metrics rather than synthesizing a misleading 0 — confirmed by querying the raw per-example `EvaluationMetricResult` rows directly in the database. |
| Evaluation persistence | VERIFIED | `EvaluationRun`/`EvaluationExampleResult`/`EvaluationMetricResult`/`EvaluationComparison` rows all persisted and re-readable via `GET /evaluation/runs/{id}` after the job completed; confirmed via both direct API calls and the live Angular UI reloading the run. |
| Evaluation frontend | PARTIAL | Benchmark Evaluation tab (upload, create, history, results dashboard, per-example viewer) implemented and verified live. NOT built: the 6-step modal wizard (a single-page form was built instead), radar/bar/confusion-matrix charts, CSV/JSON/PDF export, and "reproduce from history" — scoped down from the full Part 8 spec for time, disclosed here rather than silently dropped. |
| Real GPU execution | VERIFIED | Four real runs executed on the RTX 5060 Ti via the Docker `worker-gpu` container (two failed with real, honestly-reported errors while a packaging gap was found and fixed; the fourth succeeded completely). |
| E2E validation | PARTIAL | The upload → create → dispatch → real inference → real metrics → persist → reload → view-in-UI path was exercised live and is VERIFIED. NOT exercised live: cancellation mid-run, a GPU-OOM/worker-interruption failure mode, a duplicate dataset upload, export, and the full 15-step journey's fine-tuning-then-evaluate loop (an existing LoRA model was reused rather than fine-tuning a fresh one in this pass). |

## Fixed: Missing-Ground-Truth Display Gap

**Status: FIXED and verified live.** When an enabled metric could not be computed for any example
in a run (e.g. `exact_match` enabled on a dataset that only supplies `expected_json`, not
`reference_output`), the run-level results (`comparisons`/`aggregateMetrics` in the API response)
used to silently omit that metric entirely, instead of surfacing an explicit "not computed: missing
ground truth" row the way the per-example results already did. The underlying per-example data was
always correct and honest (every per-example row for that metric was `status=missing_ground_truth`)
— this was a display-completeness gap in the run-level summary, not a fabrication or a scoring bug.

**Fix**: `app/evaluation/orchestrator.py::_aggregate_and_compare` previously did
`if not paired_baseline: continue`, skipping the metric entirely when no example had a calculated
value for both roles. It now instead inspects each role's own per-example rows, derives the most
common non-calculated status for that role (`Counter(...).most_common(1)`), and persists an
explicit aggregate (`example_key=None`) row with `value=None` and that status (plus its
`error_detail`, when present) — still never fabricating a value, just reporting honestly *why*
there is no value, the same way a single failed example already does.

**Verified live**: a real run (EVAL-009, on the rebuilt `worker-gpu` container) enabled
`exact_match`/`token_f1` on a dataset that only supplies `expected_json`. The completed run's
`aggregateMetrics` now explicitly lists `exact_match` and `token_f1` with
`status: "missing_ground_truth"` for both `baseline` and `candidate`, while `field_f1` and
`json_validity` (which could be calculated on this dataset) are unaffected and still show real
computed values — confirming the fix doesn't disturb the ordinary working path. Also covered by
3 new unit tests in `tests/test_evaluation_orchestrator.py` (135/135 backend tests passing).

## Known Remaining Work

- Build out the full Part 8 UI (wizard modal, charts, export, reproduce-from-history).
- Persist the classification confusion matrix (currently computed, then discarded — see
  [OMNIMODEL_EVALUATION_FRAMEWORK.md](OMNIMODEL_EVALUATION_FRAMEWORK.md) Known Limitations).
- All four task types with a defined evaluation path have now been run live on the GPU:
  `question_answering`/`model_only`, `information_extraction`/`model_only`,
  `rag_question_answering`/`rag`, and `classification`/`model_only`. (`end_to_end_rag` remains
  explicitly refused, by design.)
- Exercise cancellation, GPU-OOM/worker-interruption, and duplicate-upload failure paths live.
- Add CSV/JSON export endpoints (not built this phase).
- Add the "Job Queue" and "Audit Logs" admin screens, or formally drop them from the navigation
  spec — currently absent from the sidebar by disclosed decision, not oversight.
