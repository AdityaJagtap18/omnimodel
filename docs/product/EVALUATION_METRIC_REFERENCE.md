# Evaluation Metric Reference

Every metric actually implemented in `backend/app/evaluation/metrics/` and `retrieval_metrics.py`,
with its formula, inputs, applicability, and known limitations. "Not implemented" entries at the
bottom are deliberate scope decisions, not omissions — see the reasoning given for each.

Status vocabulary every metric result uses instead of a fabricated zero (`app/evaluation/registry.py`):
`calculated`, `not_applicable`, `missing_ground_truth`, `insufficient_data`, `failed`, `unsupported`.

## Text generation / lexical overlap

| Metric | Formula | Direction | Applies to | Limitation |
|---|---|---|---|---|
| `exact_match` | 1.0 if SQuAD-normalized (lowercase, strip articles/punctuation, collapse whitespace) output == normalized reference, else 0.0 | higher is better | any task with `reference_output` | Binary and strict; a correct paraphrase scores 0. |
| `token_precision` | \|normalized-token multiset intersection(output, reference)\| / \|output tokens\| | higher is better | any | Token-level, order-insensitive. |
| `token_recall` | \|intersection\| / \|reference tokens\| | higher is better | any | Same. |
| `token_f1` | harmonic mean of the two above | higher is better | any | Standard SQuAD-style QA metric; forgiving of partial matches. |
| `rouge1_f1` / `rouge2_f1` / `rougel_f1` | ROUGE-1/2/L F-measure via the real `rouge-score` library (`use_stemmer=True`) | higher is better | any | Lexical overlap only — high overlap does not prove factual correctness, and a correct answer phrased very differently from the reference can score low. |
| `bleu` | sentence-level BLEU via `sacrebleu.sentence_bleu`, rescaled 0–100 → 0–1 | higher is better | any | Designed for machine translation; a weak, noisy signal on short single-reference QA/extraction answers — included for completeness, not recommended as a primary QA metric. |
| `semantic_similarity` | cosine similarity between the app's own `BAAI/bge-small-en-v1.5` embeddings of output and reference (vectors pre-normalized, so cosine = dot product) | higher is better | any | Reuses the exact embedding model already used for document retrieval, so no new ML dependency was introduced. Semantic similarity is not factual correctness — two sentences can be "about the same thing" and still disagree on the one number that matters. |
| `compression_ratio` | output token count / source-passage token count | lower is better | `summarization` | Says nothing about whether the summary preserved the important content; a short, wrong summary scores "well" on this metric alone. |

## Structured output / information extraction

| Metric | Formula | Direction | Applies to | Limitation |
|---|---|---|---|---|
| `json_validity` | 1.0 if any JSON object/array can be extracted from the output (tolerating markdown fences and surrounding prose), else 0.0 | higher is better | `structured_json_generation`, `information_extraction` | Doesn't check shape or content at all. |
| `json_schema_validity` | fraction of expected top-level keys present in the parsed output | higher is better | same | Presence only, not value correctness. |
| `field_precision` | of the fields the parsed output actually has, fraction whose value matches expected (recursing into nested objects/arrays, with numeric-string normalization — `"42"` == `"42.0"`) | higher is better | `information_extraction` | Flattened dotted-path comparison; doesn't score "close but not exact" numeric values specially. |
| `field_recall` | of the expected fields, fraction correctly recovered | higher is better | same | — |
| `field_f1` | harmonic mean of the two | higher is better | same | Primary structured-extraction quality metric. |
| `missing_field_rate` | fraction of expected fields entirely absent from the output | lower is better | same | — |
| `extra_field_rate` | fraction of parsed fields not in the expected schema at all | lower is better | same | Catches hallucinated fields precision/recall alone would miss. |

## Classification

| Metric | Formula | Direction | Applies to | Limitation |
|---|---|---|---|---|
| `classification_correct` | 1.0 if the model's free text was matched to exactly one known label (exact match, else unambiguous substring match, else `None`/wrong — never a guessed label), else 0.0 | higher is better | `classification` | Per-example building block only; see the run-level report below for the metrics that need the whole label set. |
| Run-level aggregate report (`compute_classification_report`, not a per-example `MetricDefinition` — computed directly by the orchestrator) | real `scikit-learn`: `accuracy`, `balanced_accuracy`, `precision/recall/f1` (macro, micro, weighted), `matthews_corrcoef` (only for exactly 2 classes — `not_applicable` otherwise), `cohens_kappa`, confusion matrix | — | `classification` | An unmatched prediction maps to a synthetic `__unmatched__` class only when at least one unmatched prediction actually occurred (so a run with no unmatched predictions never has its macro-averages diluted by a phantom always-zero class — this was a real bug caught by the test suite and fixed before release). The confusion matrix itself is computed but not yet persisted to a dedicated column/table (see Known Limitations in the framework doc). |

## RAG retrieval (`app/evaluation/metrics/retrieval_metrics.py`)

Not registered in the shared per-example registry — their input shape (`retrieved_chunks`,
`reference_passages`) genuinely differs from every other metric's `(output_text,
reference_output)` shape, so the orchestrator calls them directly in its `rag`-mode branch.

| Metric | Formula | Limitation |
|---|---|---|
| `recall_at_5`, `precision_at_5`, `hit_rate_at_5` | standard set-based recall/precision/hit-rate at k=5 | Relevance is decided by substring containment between retrieved text and a reference passage — not a human relevance judgment. |
| `mrr` | mean reciprocal rank of the first relevant result | Because the dataset's `reference_context` has no inherent ranking, every supplied passage is modeled as equally top-ranked, which weakens this metric's meaning for a generic uploaded dataset (as opposed to a real ranked retrieval call). |
| `ndcg_at_5` | standard NDCG@5 | Same ranking caveat as above. |

## Explicitly NOT implemented (and why)

| Metric / family | Why not |
|---|---|
| BERTScore | Would require downloading and running a separate large BERT-family model purely for scoring — a real new ML infrastructure cost, deferred rather than added speculatively. |
| Toxicity / PII / prompt-injection detectors | Would require new ML infrastructure (a classifier or moderation model) this application does not currently have; the spec explicitly prefers deferring over adding an unverified detector. |
| ROC-AUC, PR-AUC, log loss, Brier score | These require a calibrated class-probability distribution. This application's inference path (chat/compare, and the evaluation orchestrator) only ever returns generated text, never token-level class probabilities, and the governing spec explicitly forbids deriving probability-based metrics from generated text labels. |
| Generation-side RAG metrics (faithfulness, answer relevancy, citation precision/recall) | Require either a labeled-claims dataset or a trusted LLM-as-judge pipeline; neither exists in this application yet. |
| True end-to-end RAG evaluation (`end_to_end_rag` mode) | Needs dataset rows tied to a real, already-indexed `Document` in this app's retrieval pipeline; a generic uploaded dataset cannot reference one. Refused outright at run-creation time rather than silently degraded — see [OMNIMODEL_EVALUATION_FRAMEWORK.md](OMNIMODEL_EVALUATION_FRAMEWORK.md). |
