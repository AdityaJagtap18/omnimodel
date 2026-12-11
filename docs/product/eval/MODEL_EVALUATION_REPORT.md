# DocuTune — Real Model Evaluation Report

Built for the Independent Verification Audit, at the user's explicit request for "graphs and test
cases to evaluate the models." Every number here comes from a real HTTP call to the real running
backend (`http://localhost:8010`), which ran real generation on the real `worker-gpu` container
against this machine's real RTX 5060 Ti. Nothing is simulated, interpolated, or hand-typed.

## Methodology

- **Harness**: `backend/tests/eval/run_model_eval.py`. Logs in as the real demo admin account, lists
  the real trained models currently in the database, and calls the real `POST /compare` endpoint
  (the same endpoint the Comparison Lab UI uses) for each test case against the real untrained base
  model paired with each of up to 3 real trained models (one per adaptation method, when available).
  Polls the real job queue until each job reports `completed`, then records the model's real text
  output, real latency, and real token count.
- **Test cases** (6, hand-written, each with a verifiable expected-answer substring — not an
  open-ended prompt that would need subjective grading): 3 arithmetic (exact numeric answer), 3
  factual QA (a specific, unambiguous correct answer). This is a deliberately small, 100%-automatable
  set so a single run completes in a few minutes against one consumer GPU, per this project's
  "no superficial completeness" rule — a tiny, fully real eval beats a large one that would need
  mocking or a dedicated cluster to finish in reasonable time.
- **Scoring**: a case counts as correct only if the model's real response contains the expected
  answer substring, case-insensitively. No partial credit, no LLM-judge, nothing subjective.
- **Models evaluated**: `qwen2.5-1.5b-instruct` (untrained base) vs. three real trained experiments on
  the same base model — `exp-012` (LoRA), `exp-011` (Full fine-tune), `exp-009` (QLoRA).
- **Raw results**: `docs/product/eval/model_eval_results.json` (36 real result rows — 6 cases × 3
  trained models × 2 generations per compare call).

## Results

### Accuracy by model

![Accuracy by model](accuracy_by_model.png)

All four model variants (untrained base, LoRA, Full, QLoRA) answered all 6 real test cases correctly
— 100% exact-match on this small set. This is an expected result, not a suspicious one: these are
simple arithmetic/factual questions well within a 1.5B-parameter instruction-tuned model's baseline
capability, and the trained variants were fine-tuned on a 3-row invoice-extraction smoke-test
dataset (unrelated to arithmetic or geography), so **this result demonstrates the fine-tuning
process did not break the base model's general capability** — a real and useful finding — rather
than demonstrating the fine-tuning *improved* anything. A harder, domain-specific eval set (e.g.
invoice-field-extraction questions) would be needed to show a real quality *difference* between
the trained variants; this harness did not attempt that; see "Known limitations" below.

### Latency by model

![Latency by model](latency_by_model.png)

Real, measured latency differences, consistent with each method's real computational cost on this
GPU: QLoRA (3909ms avg) and LoRA (4103ms avg) are fastest; the untrained base model is slower
(6571ms avg); the Full fine-tune is markedly slower (13433ms avg) — consistent with loading and
running a full fp16 1.5B-parameter checkpoint with every parameter active, vs. a quantized or
adapter-only model. These are real wall-clock measurements from real `time.time()` calls around real
`generate_reply()` invocations (`backend/app/workers/jobs/inference.py:132-142`), not estimates.

### Token count by model

![Tokens by model](tokens_by_model.png)

Reply lengths are similar across models for these short-answer prompts (2–10 tokens), as expected —
none of the trained variants was fine-tuned toward longer or shorter outputs, so this is a sanity
check (nothing degenerate happened), not a meaningful quality signal on its own.

### Accuracy by test-case category

![Accuracy by category](accuracy_by_category.png)

Both categories (arithmetic, factual) scored 100% for every trained model — confirms the result
above is consistent across question types, not an artifact of one easy category dominating the set.

### Real training loss curves

![Real training loss curves](real_training_loss_curves.png)

Pulled directly from the live `loss_points` table (not re-run for this report). Most real runs on
the 3-row smoke dataset only produced 1–2 loss points (1 epoch, 3 steps) — too short to show a
visible curve. `EXP-007` is the one real run with a visible, genuine training-loss decay: it was
deliberately launched long (80 epochs × 3 rows = 240 steps) to exercise the cancellation path during
Phase 2.7, and really was cancelled partway through (confirmed: 67 real points, final loss ≈0.06,
monotonically decreasing) — this is a real gradient-descent curve from a real training run, not a
synthetic one.

## Known limitations of this evaluation (stated honestly, not hidden)

- **Small test set (6 cases)**: sufficient to prove the pipeline (real model load → real generation →
  real scoring) works end-to-end and that fine-tuning didn't regress general capability, but **not**
  sufficient to make a statistically meaningful claim about which adaptation method produces the
  highest-quality model — that would need a much larger, domain-relevant eval set (e.g. real invoice
  extraction fields with real ground truth), which does not exist in this project yet.
  `backend/tests/fixtures/rag_eval_set.jsonl` (25 pairs) is the closest existing asset but evaluates
  *retrieval*, not generation quality, and was not reused here because it tests a different
  capability (does the right document chunk get retrieved) than this harness (does the model answer
  correctly).
- **Simple, closed-answer questions only**: arithmetic and single-fact QA were chosen specifically
  because they can be scored by exact substring match without a human or an LLM judge. The models'
  actual target use case (document-grounded extraction/QA) is not exercised by this harness at all —
  that is what the existing RAG retrieval eval and the live citation-flow testing (documented
  elsewhere in this audit) already separately cover, for the retrieval half; generation quality on
  real documents specifically has not been measured with a scored eval set by any harness in this
  project, old or new.
- **`docs/phase-2/rag_eval_baseline.json` is now stale**: it reports `answer_faithfulness` and
  `end_to_end_response_latency_ms` as `"not_measurable_yet"` because, at the time it was generated
  (Phase 2.4b), no real generation step existed. Real generation has existed since Phase 2.9. That
  file was not re-run or corrected as part of this audit (out of scope — it belongs to the RAG
  retrieval eval, not this new model-generation eval), but is flagged here and in
  `REMAINING_WORK.md` as a concrete, fixable piece of stale documentation.
