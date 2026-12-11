# DocuTune — Remaining Work

Date: 2026-12-10. Derived from `INDEPENDENT_VERIFICATION_AUDIT.md` and
`PRD_VS_IMPLEMENTATION_MATRIX.md`. Ordered by priority; "Confirmed defects" are real, independently
re-verified problems — not speculation.

## Confirmed defects

### 1. Deploying a model does not change what Chat uses (Medium severity)

**What**: the PRD explicitly states "'Deploy' means: mark a trained model as the one the Chat screen
uses next." In the real, running code, `frontend/src/app/core/services/model-registry.service.ts`'s
`getChatModelOptions()` (lines 128–132) does not filter or sort by `status === 'deployed'`, and
`frontend/src/app/features/user/chat/chat.ts:41` defaults to whichever model that unsorted list
happens to return first. Live-confirmed this audit: deploying `exp-005` did not change Chat's default
selection (still `exp-012`), and the dropdown shows no indication of which model is deployed at all.

**Fix**: in `getChatModelOptions()`, sort the deployed model (if any) to the front of the list and
mark its `sublabel` distinctly (e.g. `"LoRA · Deployed"` instead of `"LoRA · Trained"`); in `chat.ts`,
default `modelId` to the deployed model's id when one exists, falling back to the current
first-in-list behavior when nothing is deployed. Estimated effort: small (a few hours) — the data
(`status`) already exists on every `TrainedModel` row returned by `GET /models/trained`; no backend
or schema change is needed.

### 2. Comparison Lab's "conditional" metrics fallback is actually unconditional (Low-Medium severity)

**What**: the PRD describes EM/F1/JSON-validity as "shown only when the prompt actually carries
machine-checkable ground truth." No code anywhere populates a `metrics` object on an ad hoc
`/compare` result (`backend/app/workers/jobs/inference.py`'s `run_compare_inference`/`_run_one`
never sets one). The frontend's conditional branch for showing it is real but permanently
unreachable with the current backend.

**Fix options, not mutually exclusive**:
- (a) **Correct the documentation** to state plainly that ad hoc Comparison Lab/Compare Models runs
  never show automated metrics today — the honest fallback is the *only* path, not a conditional one
  — and that a future ground-truth-detection mechanism could change this. Lowest effort, ships
  immediately.
- (b) **Build the actual mechanism**: let a user optionally supply an expected answer alongside an ad
  hoc comparison prompt (a new, small, optional UI field), and compute real exact-match/JSON-validity
  against it server-side. Larger effort; a real feature, not a one-line fix.
- Recommendation: do (a) now (documentation correction, near-zero risk), consider (b) only if a real
  user need for it is identified later.

### 3. Dataset-profiling empty state cites the wrong phase (Low severity, cosmetic)

**What**: `frontend/src/app/features/admin/datasets/datasets.html:65-68` says profiling will arrive
"once dataset profiling (Phase 2.4b) is implemented" — Phase 2.4b's actual scope
(`docs/backend/09-implementation-roadmap.md:122-141`) was document/RAG intelligence, not dataset
profiling, which was never scheduled in any completed phase.

**Fix**: remove the specific phase citation from the copy (say "not yet implemented" without naming
a phase that never covered it), or correctly schedule it into a real future phase if one is planned.
Effort: trivial, one string change.

### 4. Orphaned dead-code file (Low severity, zero functional impact)

**What**: `frontend/src/app/core/services/deployment.service.ts` is a complete Phase-1 mock-data
service with hardcoded fake deployment rows, imported by nothing.

**Fix**: delete the file. Effort: trivial. No test or route references it, confirmed by
`grep -rln "deployment.service" --include="*.ts" .` returning zero results.

### 5. `rag_eval_baseline.json` is stale (Low-Medium severity, documentation integrity)

**What**: `docs/phase-2/rag_eval_baseline.json` still reports `answer_faithfulness` and
`end_to_end_response_latency_ms` as `"not_measurable_yet"`, which was true when it was generated
(Phase 2.4b, before real generation existed) and has been false since Phase 2.9.

**Fix**: re-run `backend/tests/eval/run_rag_eval.py` (extended to call the real chat-inference
endpoint for the "answer" half, now that one exists) and commit a refreshed baseline. Effort:
moderate — the eval script needs a real generation call added, not just a re-run.

## Incomplete features (by design — not defects, listed here only so a reader has one place that
says what is and isn't done; see each item's "non-goal" status in the PRD and this audit's §4)

- Dataset profiling (train/val/test split, quality score, version history, content preview) — not
  started, honestly presented.
- DoRA, rsLoRA adaptation methods — modeled, correctly shown as "Planned," not trainable.
- Model drift monitoring, alerting engine — not started, honestly presented.
- Comparison Lab run history/persistence — intentionally not persisted.
- Independent model-serving endpoint — deployment remains a pointer, not a server.

## Test-infrastructure gaps (not features, but real gaps in how confidently this product's
correctness can be *re-checked* going forward)

- **Zero automated frontend tests** (`*.spec.ts` count: 0). Any future change to a shared component
  has no automated regression net across the ~19 routes that consume it.
- **No Playwright/Cypress E2E suite.** Every "browser-verified" claim in this project's history is a
  one-time manual session, not a repeatable, CI-runnable check.
- **`worker-cpu-inference` and `worker-gpu` have no Docker healthcheck** defined — a silently crashed
  worker container currently looks identical to a healthy one in `docker compose ps`.
- **The automated pytest suite never exercises a real Redis server, a real RQ worker process, or real
  GPU training** — by design (fast, deterministic CI), but this means the suite's "103 passed" number
  does not, by itself, prove GPU training works; that proof rests on this audit's independent manual
  re-verification (§3.5 of the main audit), not on the test suite.

## Prioritized remediation plan

1. **Fix #1 (deploy → Chat wiring)** — highest priority: it's the one place a PRD sentence describes
   a mechanism that does not exist, and it's a small, low-risk fix.
2. **Documentation corrections (#2a, #3)** — near-zero effort, removes two real-but-small
   PRD/code mismatches immediately.
3. **Delete dead code (#4)** — trivial, pure cleanup.
4. **Refresh the RAG eval baseline (#5)** — moderate effort, restores documentation integrity for a
   number this audit's own methodology (cross-checking claims against evidence) depends on others
   being able to trust later.
5. **Add a minimal frontend smoke-test suite** (even 5–10 `.spec.ts` files covering the shared
   component library) and a Docker healthcheck for both worker containers — these are investments in
   future confidence, not fixes for a currently-broken behavior, so they are lower priority than items
   1–4 but materially reduce the risk noted in the main audit's §5 ("no frontend regression safety
   net").
6. **If a portfolio/demo need arises for showing fine-tuning *improves* something measurable**, build
   a real, domain-specific generation-quality eval set (e.g. on the existing invoice-extraction
   dataset) — this is new scope, not a fix, and should be sized and agreed on its own before starting.
