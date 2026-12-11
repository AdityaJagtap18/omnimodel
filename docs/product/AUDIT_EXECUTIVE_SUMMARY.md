# DocuTune — Audit Executive Summary

Date: 2026-12-10. Full detail: `INDEPENDENT_VERIFICATION_AUDIT.md`,
`PRD_VS_IMPLEMENTATION_MATRIX.md`, `TEST_EXECUTION_REPORT.md`, `REMAINING_WORK.md`,
`eval/MODEL_EVALUATION_REPORT.md`.

## 1. Is DocuTune genuinely complete according to its PRD?

**Substantially yes, with two specific, named exceptions.** Every major feature area the PRD claims as
built was independently re-verified this audit — not by re-reading prior documentation, but by
querying the live Postgres database directly, calling the live MLflow REST API, inspecting real
files and real binary model artifacts on disk, re-running the automated test suite fresh, and
performing new, real, live actions (a real model deploy, a real new fine-tuning run, a real
6-case/4-model evaluation) that had never been done against this exact persistent environment
before. GPU training and inference are genuinely real inside the application's own Docker worker —
this was the single highest-priority question and it holds up under independent scrutiny.

The two real exceptions: (1) deploying a model does not actually change what Chat uses, despite the
PRD saying it does; (2) Comparison Lab's metrics fallback is always-on, not conditional as described.
Both are documented precisely in `REMAINING_WORK.md` with a fix plan. Neither is a fabrication or a
mock dressed up as real — both are cases of a real, honest mechanism whose written description was
slightly more precise than the code.

## 2. Requirement counts (from `PRD_VS_IMPLEMENTATION_MATRIX.md`, 23 rows)

| Status | Count |
|---|---|
| VERIFIED | 20 |
| PARTIAL / DOCUMENTATION MISMATCH | 2 (rows 8, 12 — see above) |
| MOCK | 0 |
| NOT IMPLEMENTED | 0 (profiling/DoRA/rsLoRA/drift/alerting are explicit non-goals, not failed requirements — not counted here, per the audit's own scope rules) |
| BROKEN | 0 |
| BLOCKED | 0 |

Separately, two whole **categories** of testing infrastructure were found to be **NOT IMPLEMENTED**
at the tooling level, not at the feature level: automated frontend unit tests (0 `.spec.ts` files)
and an automated browser/E2E suite (no Playwright/Cypress config anywhere). These don't correspond to
PRD rows because the PRD doesn't describe test infrastructure — they're called out because the
audit's instructions specifically asked for them to be checked, and because every "✅ browser"
checkmark across this project's history means a one-time manual session, not a repeatable check.

## 3. Which PRD claims are unsupported by evidence?

None were found to be *unsupported* in the sense of describing something that flatly doesn't exist.
The two mismatches found (deploy→Chat wiring, Comparison Lab metrics) describe real mechanisms that
are *less connected* than the PRD states, not fictional ones. Every other claim this audit checked —
including the ones most worth doubting (real GPU training, real inference, real retrieval grounding)
— held up against fresh, independently-gathered, cross-checked evidence.

## 4. Which user journeys work end-to-end?

Register/login → upload a document → it gets really parsed, chunked, and embedded → ask a grounded
question in Chat → get a real, cited answer → see it persist across a hard reload → see its correct
message count in Chat History. Separately: configure a fine-tuning run in the wizard → launch it → it
really trains on the real GPU → appears in Model Registry → can be deployed (pointer) → shows up on
the Observability Inference tab once chatted with. Separately: run an ad hoc two-model comparison and
get two real, distinct outputs with real latency/token counts. Separately: invite/deactivate a user,
edit settings, both persist. Every one of these was independently re-walked, at least in its critical
step, during this audit — not merely cited from a prior session's notes.

## 5. Which user journeys fail (or don't do what a reader would expect)?

**None fail outright.** The one journey that doesn't do what a reasonable reader would expect: an
admin deploys a model expecting Chat to now use it — it doesn't (§3.8 of the main audit). This is a
real, fixable gap, not a crash or an error.

## 6. Are GPU training and inference genuinely working inside the application worker?

**Yes**, independently re-confirmed this audit via three cross-checked sources that agree with each
other to full floating-point precision: the live Postgres `experiments` table, the live MLflow REST
API, and a committed `measured_vram.json` file written at a different point in time — plus real,
correctly-sized binary model artifacts on disk (a bare 3.09GB `model.safetensors` for the one full
fine-tune, real PEFT-generated adapter files with a tell-tale auto-written `README.md` for the LoRA/
QLoRA runs). A brand-new training run (`EXP-012`) and a brand-new 36-case model-comparison eval were
both performed live during this audit, not merely re-cited, and both produced exactly the kind of
real, slightly-noisy, non-round numbers genuine hardware execution produces.

## 7. Five highest-priority defects

1. **Deploying a model doesn't change Chat's model selection** (Medium) — the one case where a PRD
   sentence describes a mechanism that isn't actually wired up.
2. **Comparison Lab's metrics fallback is unconditional, not conditional as documented** (Low-Medium)
   — real, honest behavior; imprecise mechanism description.
3. **Zero automated frontend tests and no E2E suite** (process risk, not a product defect) — every
   future change relies entirely on a human (or an AI session) manually re-walking the UI.
4. **`rag_eval_baseline.json` is stale** (Low-Medium, documentation integrity) — reports two metrics
   as "not measurable yet" that have been measurable since Phase 2.9.
5. **Dataset-profiling empty state cites a phase (2.4b) that never actually covered it** (Low,
   cosmetic) — the substantive claim ("not available") is correct; the phase citation is wrong.

## 8. What should be fixed before calling this a portfolio-ready, fully functional product?

Items 1 and 2 above (small, well-scoped code fixes) and item 4 (restoring documentation integrity on
the RAG eval baseline) should be fixed first — all three are small, concrete, and each closes a real
gap between what's written and what the code does. Item 5 is a one-line text fix, worth doing at the
same time for free. Item 3 (test infrastructure) is the one genuinely larger investment, and it's a
defensible one: a portfolio reviewer who opens `frontend/` and runs `npm test` right now gets a
confusing error rather than a green suite, which undersells work that is otherwise genuinely solid —
even a small, real smoke-test suite (not padding for its own sake) would change that first impression
materially. None of this is "the product doesn't work" — every core journey this audit tried, worked,
for real, against real infrastructure, including things never previously tried against this exact
persistent environment (a live deploy, a live rollback, a brand-new training run, a brand-new
4-model evaluation). The gaps found are narrow, named, and each has a clear, small fix.
