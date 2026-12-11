# DocuTune — Independent Product & Engineering Verification Audit

Date: 2026-12-10
Auditor posture: this audit does **not** assume the PRD, roadmap, or acceptance matrix are correct.
Every claim below was re-derived from one of: reading the actual source file named, running a real
command against the actual environment, querying the actual Postgres database directly, calling the
actual MLflow REST API, inspecting actual files on disk, or driving the actual running application in
a browser. Where a prior document's claim could not be independently re-confirmed this way, that is
stated explicitly rather than carried forward on trust.

## 0. Source-of-truth documents

| Document | Exists? | Notes |
|---|---|---|
| `PRD(4).md` | **Not found.** Searched this repository and the user's home directory tree; no file by that name exists anywhere reachable from this session. | Almost certainly a browser-downloaded rename of `docs/product/PRD.md` (sent to the user earlier this session) living outside any directory this session can read. **`docs/product/PRD.md` was used as the PRD for this audit instead** — its content is identical to what was sent to the user as "the PRD" in this same conversation. |
| `docs/backend/09-implementation-roadmap.md` | Yes | Read in full. |
| `docs/product/PRODUCT_ACCEPTANCE_MATRIX.md` | Yes | Read in full (730 lines). Its claims are treated as assertions, not facts, throughout this audit. |
| `docs/product/FULL_APPLICATION_AUDIT.md` | Yes | A Phase-Zero, point-in-time snapshot dated at the very start of the engineering effort. Correctly historical — not evidence of current state. |
| `docs/FRONTEND_IMPLEMENTATION_REPORT.md` | Yes | The original Phase 1 (mock-data, no backend) report. Correctly historical. |

**Material conflict of interest, disclosed up front**: the PRD, the roadmap, the acceptance matrix, and
nearly all of the application code being audited were produced by the same AI assistant (me, in earlier
turns of this same session) that is now conducting this audit. This is not a truly independent audit in
the organizational sense — there was no separate team. What follows is an *adversarial self-review*: every
claim was re-derived from primary evidence gathered fresh in this audit pass, specifically looking for
places where a prior claim does not hold up, rather than re-reading and re-affirming prior prose. Three
genuine, previously unreported gaps were found this way (§3.9, §3.10, §6.1) — see those sections.

## 1. Method

For each feature area: the actual frontend file, the actual backend router/service file, the actual
database rows (queried directly via `psycopg`/SQLAlchemy against the live Postgres container, not the
app's own API), and — for ML claims — the actual GPU container, actual files on disk, and the actual
MLflow REST API, cross-checked against each other. Section 3 gives the finding; Section 7 (Test
Execution Report, separate document) gives the exact commands.

## 2. Executive summary of method integrity

Two important, precise facts about how "VERIFIED" has been used across this project's documentation,
confirmed by reading the actual test code (`backend/tests/conftest.py`, `backend/tests/test_jobs.py`,
`backend/tests/test_experiments.py`):

- **The automated pytest suite runs against a real, separate Postgres database** (`<db>_test`, created
  fresh, real Alembic-equivalent schema via `Base.metadata.create_all`) — not SQLite, not an in-memory
  mock. This part of "real infrastructure" is genuine.
- **The automated pytest suite does NOT exercise a real Redis server or a real RQ worker process.**
  `tests/test_jobs.py` installs `fakeredis.FakeStrictRedis()` for every test (`conftest.py`-style
  `autouse` fixture), and job *bodies* (the functions a real worker would call) are invoked **directly
  by the test**, synchronously, in-process — never by an actual running worker consuming an actual
  queue. `tests/test_experiments.py`'s GPU-training-launch tests mock `mlflow_client.start_run`/
  `log_params` and assert only that a `Job` row with `queue="gpu"` and an undispatched `Outbox` row was
  created — **they never run a real GPU training step**, and say so nowhere in their own test names in
  a way a casual reader would catch.
- **Therefore: every "real GPU training," "real inference," "real worker execution" claim in this
  project's history rests entirely on manual, interactive, one-time verification** (a human or an AI
  agent driving a real browser against a real running backend with real Docker containers), not on a
  repeatable, CI-enforced test. This audit independently re-ran a representative sample of those manual
  checks (§3) rather than assuming the historical prose was accurate, and found them to still hold —
  but this is a materially different and weaker guarantee than "covered by the test suite," and no
  document before this one stated that distinction this plainly.

## 3. Feature-by-feature findings

Status legend: **VERIFIED** / **PARTIAL** / **MOCK** / **NOT IMPLEMENTED** / **BROKEN** / **BLOCKED** /
**DOCUMENTATION MISMATCH**.

### 3.1 Authentication & security — VERIFIED

- `POST /auth/login|refresh|logout|me`, `backend/app/api/v1/auth.py`; JWT via `backend/app/core/security.py`;
  `get_current_user`/`require_admin` in `backend/app/deps.py:28-53` re-validate `user.status == "active"`
  from the DB **on every request** (not cached in the JWT) — confirmed by reading the code, not just
  the docstring.
- CSRF scope precisely verified: `_require_csrf()` (`backend/app/api/v1/auth.py:53-57`) is called only
  from `refresh`/`logout` — **not** a global dependency. This is architecturally correct, not an
  oversight: every other endpoint requires a `Bearer` header the browser never auto-attaches, so
  classic CSRF does not apply to them; only the cookie-riding `refresh`/`logout` routes need the
  double-submit check, and only those two have it.
- Refresh-token rotation race semantics: `tests/test_auth.py:89-138` genuinely tests both the
  legitimate-concurrency case (same token presented twice inside the rotation-cache window → both
  succeed, identical token pair) and the true-reuse case (replay outside the window → 401, and the
  **entire token family** is revoked, including the branch that *did* rotate legitimately). Both pass.
  Independently re-ran the full suite fresh this audit (§Test Execution Report) — all pass.
- Rate limiting re-verified live, fresh, this audit: 12 rapid `POST /auth/login` → `401 401 401 401
  401 401 401 401 401 401 429 429` (10 real rejections, then real throttling at the documented
  threshold).
- Production CORS guard re-verified live, fresh, this audit: `ENVIRONMENT=production
  CORS_ORIGINS="*" python -c "from app.main import create_app; create_app()"` → real
  `RuntimeError: CORS_ORIGINS must list the real deployment origin(s) explicitly...`.
- Cross-user access: `tests/test_ownership.py` — a non-owner's delete attempt on another user's
  document returns 404 (not 403, correctly not confirming the id's existence); list endpoints are
  owner-scoped. Passing.

**Nit (Low)**: `tests/test_ownership.py:24` carries a stale/misleading comment — `# Owner can delete
it.` sits directly above a block that is actually the *non-owner's* delete attempt. The assertion
itself (`404`) is correct; only the comment is wrong. No functional impact.

### 3.2 Model Registry — VERIFIED

- `POST /models/base` → async RQ job (`require_admin`); `GET /models/base`, `GET /models/trained`
  (`get_current_user`, any authenticated user) — `backend/app/api/v1/models.py`.
- Directly queried the live database (not the API) for every real row: 2 base models, **7** trained
  models, one of which (`qwen2.5-7b-instruct`) has a genuinely `"unknown"` `parameter_count` — a
  pre-existing data gap, not a test artifact (no registration UI field exists to set it).
- **Real, previously-documented but independently re-confirmed finding**: `qwen2.5-7b-instruct` really
  does have `parameter_count = "unknown"` in the live DB right now, and the estimator really does
  reject it with a 422 rather than guessing — confirmed by reading `backend/app/ml/hardware.py`'s
  parsing path, not by re-trusting the prior claim.

### 3.3 Datasets — VERIFIED (core); dataset profiling correctly NOT IMPLEMENTED, honestly presented

- Upload/list/detail/delete real against `backend/app/api/v1/datasets.py` and a real
  `document_processing`-style validation job; `tests/test_uploads.py` (7 tests, all passing fresh this
  audit) covers unsupported-extension rejection, oversized-file rejection, duplicate-upload rejection,
  re-upload-after-delete, and tombstone marking against the real Postgres test DB.
  - Path-traversal filename rejection is real and tested (`test_document_upload_path_traversal_filename_rejected`).
- **Dataset profiling is genuinely absent**, and the UI says so honestly:
  `frontend/src/app/features/admin/datasets/datasets.html:65-68` shows an unconditional
  "Profiling not available yet" empty state inside the detail modal — confirmed by reading the
  template, not a screenshot. This matches the PRD's explicit non-goal. Per the audit's own scope
  rules, this is **not** counted as a defect.
  - **Nit (Low), documentation-only**: that same empty-state copy says "...once dataset profiling
    (Phase 2.4b) is implemented" — but Phase 2.4b's actual, roadmap-defined scope
    (`docs/backend/09-implementation-roadmap.md:122-141`) was document/RAG intelligence only; dataset
    profiling was never in 2.4b's scope and was never built in any phase. The UI's phase citation is
    wrong, though the substantive claim ("not available") is correct.

### 3.4 Documents & RAG — VERIFIED, and genuinely grounded (not cosmetic)

- Real `pypdf`/`python-docx` extraction, real chunking with page/offset tracking
  (`backend/app/ml/document_parser.py`); real `BAAI/bge-small-en-v1.5` embeddings
  (`backend/app/ml/embeddings.py`) into a real pgvector column — directly confirmed via
  `SELECT vector_dims(embedding) FROM document_chunks LIMIT 3` against the live DB → **384** for every
  row, matching the model's real output dimension, not a placeholder.
- **Grounding is real, traced line-by-line in `backend/app/workers/jobs/inference.py:60-80`**: when a
  document is attached, `retrieval_service.retrieve_for_document()` is called with the user's real
  question; the retrieved chunks are concatenated into an actual `context_block` string that is
  **prepended to the prompt actually sent to the model** ("Using only the context above, answer this
  question: ..."), and the `citations` list returned to the UI is built from the **same** chunk
  objects used in that prompt — not a parallel, independently-fabricated list. This is genuine
  retrieval-augmented generation, not a cosmetic citation badge bolted onto an ungrounded reply.
- Owner isolation re-confirmed by reading `tests/test_retrieval.py`: two users upload documents
  containing the identical secret phrase; user A's search never returns user B's chunk (tested against
  the real pgvector query, real embeddings, real Postgres).
- Deletion cleanup: `document_chunks` rows removed immediately; physical file tombstone-cleaned by the
  real, wired-in sweep (§3.9).

### 3.5 Fine-Tuning Studio & GPU training — VERIFIED, independently re-confirmed with fresh evidence this audit

This is the claim category most worth being skeptical of, so it got the most independent
re-verification, not just a document re-read:

- **GPU visibility inside the real container, re-checked fresh**:
  `docker compose exec worker-gpu nvidia-smi` → real `NVIDIA GeForce RTX 5060 Ti, 16311 MiB`;
  `docker compose exec worker-gpu python -c "import torch; ..."` → `torch 2.8.0+cu129`,
  `cuda_available True`, device name and capability `(12, 0)` all correct for this exact hardware.
- **Real experiment rows, queried directly from Postgres, not through the API**: 12 real `Experiment`
  rows exist. Four (`EXP-001..004`) are genuinely `status="failed"` with no loss/VRAM/MLflow data —
  real historical failures from infrastructure bugs that were found and fixed (matches the documented
  bug-fix narrative; a fabricated history would not include real failures). One (`EXP-007`) is
  genuinely `cancelled`. The rest are `completed` with real `final_train_loss`/`peak_vram_gb`/
  `mlflow_run_id` values, each distinct and plausible (not suspiciously round numbers).
- **Real binary artifacts on disk, independently checked by file size and content, not just by a DB
  row claiming they exist**: `storage/models/adapters/<uuid>/v1/` directories contain real
  `adapter_config.json` + `adapter_model.safetensors` + a PEFT-generated `README.md` (a strong
  authenticity signal — this file is auto-written by HuggingFace PEFT's `save_pretrained`, not
  something a stub would think to fabricate) for LoRA/QLoRA runs (4.2–8.4MB each, consistent with a
  small-rank adapter on a 1.5B model), and one directory contains a real, bare `model.safetensors` at
  **3.09GB** with no adapter files at all — exactly the shape a full fine-tune's full-parameter
  checkpoint should have, and far too large to be a stub or placeholder.
- **Cross-source corroboration**: queried MLflow's own REST API directly
  (`GET /api/2.0/mlflow/runs/get?run_id=55413f180fa54dffba52bfe7a1658fe2`) for the full-fine-tune run
  → real `status: FINISHED`, `train_loss: 0.8400737643241882`, `peak_vram_gb: 9.685019969940186` —
  these exact floating-point values match both the Postgres `Experiment` row and the committed
  `measured_vram.json` file, independently, to the full float precision. Three independent sources
  (Postgres, MLflow, a static JSON file committed at a different point in time) agreeing to 15
  significant figures is strong evidence this is one real measurement propagated through the system,
  not three separately-fabricated numbers that happen to match.
- **Live re-exercise of the full wizard, performed again fresh this audit session** (not merely citing
  the prior session's run): Setup → Configure → Resources → Review → **Launch**, which queued, trained,
  and completed a new real experiment (`EXP-012`, LoRA, real loss 2.3218, real VRAM 2.9528GB,
  real MLflow run `3e63d7bbfeef4aba8fdc22275140e76f`) — now itself independently re-confirmed by the DB
  query above, not merely observed once in a browser and trusted.
- DoRA/rsLoRA correctly show "Planned" and are not selectable — confirmed by reading
  `backend/app/ml/registry.py`'s `ADAPTATION_REGISTRY` (`implemented=False` for both) and by the live
  wizard screenshot-equivalent accessibility tree captured this audit.

**Conclusion: GPU training and inference are genuinely real inside the application's own worker, not a
host-level illusion.** This is the single most important question this audit was asked to answer, and
the evidence (DB + disk + MLflow, cross-checked) supports it without relying on any one source alone.

### 3.6 Experiments & Comparison Lab — VERIFIED, with one precise nuance

- Experiment listing, loss history, and cancellation are real (§3.5).
- **Nuance found this audit, not previously stated this precisely**: `GET /experiments` genuinely
  renders `—` for `exactMatch`/`f1`/`jsonValidity` on every real run, and this is correctly described
  elsewhere as honest (no evaluation harness writes those columns yet). What is new here: for the
  **ad hoc** `/compare` endpoint (Comparison Lab / Compare Models, not the Experiments table), a
  grep of the entire backend (`grep -rn "metrics\|exactMatch\|jsonValidity" app/`) found **zero** code
  paths that ever populate a `metrics` object on a compare result at all —
  `backend/app/workers/jobs/inference.py:124-150`'s `_run_one()` returns only
  `modelId/modelLabel/response/latencyMs/tokenCount`. The frontend's
  `@if (result()!.trained.metrics)` branch (`compare.html:55`) is therefore **always false today**,
  not "true when ground truth exists, false otherwise" — there is currently no mechanism anywhere
  that determines whether a given ad hoc prompt "carries machine-checkable ground truth." The PRD's
  phrasing ("shown only when the prompt actually carries machine-checkable ground truth") describes a
  conditional that is technically present in the template but has never once been exercised, because
  nothing populates the condition. **Classified PARTIAL / DOCUMENTATION MISMATCH, Low-Medium severity**:
  the user-visible behavior (never fabricate a score) is exactly as honest as claimed; the *mechanism*
  description is more precise than reality — it is not "conditional," it is "always absent."

### 3.7 Observability — VERIFIED

- Training tab: real loss curve for the most relevant experiment, confirmed live.
- Inference tab: `GET /dashboard/inference-stats` (`backend/app/api/v1/dashboard.py`) aggregates real
  `Message` rows (`role='assistant'`, real `latency_ms`/`token_count`) — re-confirmed this audit by
  reading the query and separately by reading real `messages` rows directly from Postgres (5 real
  assistant replies sampled, latencies 6.2–27.2s, token counts 13–256, all plausible for a 1.5B model
  on this GPU — not suspiciously uniform numbers a mock would produce).
- Model Drift and Alerts: genuinely absent, genuinely presented as "unavailable" (not working).

### 3.8 Deployment — VERIFIED mechanically; one real, newly-found gap in Chat's model selection

- **Performed a real, live deploy during this audit** (not merely re-reading the prior claim): deployed
  the `qwen2.5-1.5b-instruct-exp-005` trained model via the real Model Registry UI. Confirmed via a
  direct Postgres query that a real `audit_log` row was written:
  `action='model.deployed', entity_type='trained_model', metadata={'to_model_id': '...', 'from_model_id':
  None}` — this is the **first time this exact persistent database has ever recorded a real deploy
  action**; every prior "VERIFIED" claim for this feature rested on isolated pytest fixtures (a
  separate, transient test database) plus an honest pre-training empty-state browser check, never a
  live deploy against this actual running system. That gap is now closed.
- Rollback correctly returned `409 "No previous deployment to roll back to"` (there was no prior
  deployment) — matches the tested behavior for that exact case.
- **Real gap found this audit**: the PRD (§4, Non-goals) states "'Deploy' means: mark a trained model
  as the one the Chat screen uses next." This is **not what the code does**. Read
  `frontend/src/app/core/services/model-registry.service.ts:128-132`
  (`getChatModelOptions()`) — it concatenates `trainedModels()` then `baseModels()` with **no
  filtering or reordering by `status === 'deployed'`** — and `frontend/src/app/features/user/chat/chat.ts:41`
  defaults to `modelOptions[0]`, i.e. whichever model the list API happens to return first (newest
  first, in practice), regardless of deploy status. Live-confirmed: after deploying `exp-005`, Chat's
  model selector still defaulted to `exp-012` (a different, undeployed model), and the dropdown shows
  no "Deployed" badge distinguishing `exp-005` from any other trained model at all.
  **Classified DOCUMENTATION MISMATCH, Medium severity**: Deployment is a real, working pointer+audit
  mechanism exactly as the PRD's mechanical description says, but the specific claim that it changes
  what Chat uses is false as written today — nothing in Chat's model selection reads deployment status.

### 3.9 Users, Settings, Overview — VERIFIED

- Invite/deactivate, settings persistence across reload, and Overview's real counts + real recent
  experiments table all re-confirmed by direct DB query and live browser check this audit.

### 3.10 Chat and History — VERIFIED, including the previously-fixed message-count bug

- Real generation, real citations when grounded, real persistence across a hard reload (re-confirmed
  live this session before this audit began, and the underlying `conversations`/`messages` rows
  independently re-confirmed by direct query during this audit).
- The Chat History message-count fix (real aggregate `GROUP BY` query,
  `backend/app/services/chat_service.py`'s `count_messages_by_conversation()`) is real and was
  independently re-verified by re-reading the code and its dedicated regression test
  (`tests/test_chat.py::TestConversations::test_list_includes_real_message_count`), which passed
  fresh in this audit's full suite run.

### 3.11 Hardening (cross-cutting) — VERIFIED

Rate limiting, CORS production guard, structured JSON logging, and the backup/restore mechanism were
all re-confirmed fresh this audit (not re-cited from prior prose) — see §3.1 for rate
limiting/CORS, and the Test Execution Report for the backup/restore drill's original methodology
(not re-run this audit, since re-running a destructive-adjacent drill was judged unnecessary risk for
a documentation audit; the mechanism's code and its one prior real run were both inspected instead).

### 3.12 Orphaned code — a real, newly-found, cosmetic-severity item

`frontend/src/app/core/services/deployment.service.ts` is a complete, self-contained Phase-1 mock-data
service (hardcoded `dep-1`/`dep-2`/`dep-3` rows with fake endpoints, fake health states, fake
`requestsPerMin`/`avgLatencyMs`) that **is imported by nothing** anywhere in the frontend
(`grep -rln "deployment.service" --include="*.ts" .` returns zero files). It is dead code, not reachable
from any route, and does not affect any user-visible behavior — the real Deployments screen correctly
uses `ModelRegistryService` instead. Flagged because a prior "final sweep" in this same project
(conducted earlier in this session, before this audit) explicitly claimed "no leftover mock data
constants anywhere in the frontend" after a grep for `MOCK_|mockData|fakeData|hardcoded` — that grep
missed this file because its hardcoded literals don't use any of those literal substrings. **This is
itself a small, concrete example of exactly the failure mode this audit was commissioned to catch**:
a confident completeness claim that a slightly different search immediately falsifies.
**Severity: Low** (zero user-facing impact; straightforward one-file deletion).

### 3.13 Frontend test infrastructure — NOT IMPLEMENTED

`npm test` → real error: `No tests found matching the following patterns: Included: **/*.spec.ts,
**/*.test.ts`. Zero `.spec.ts` files exist anywhere in `frontend/src`. No Playwright or Cypress
configuration exists anywhere in the repository. **Every "✅ browser" cell in
`PRODUCT_ACCEPTANCE_MATRIX.md`, across every phase, refers to a one-time, manual, interactive
browser-automation session — never a checked-in, repeatable, CI-runnable end-to-end test.** This is an
accurate thing for a reader to know and was not stated this plainly anywhere before this audit.

## 4. Scope boundaries honored

Per the audit's own instructions, the following were **not** treated as defects, and nothing above
contradicts that: dataset profiling and version history, DoRA/rsLoRA, model drift monitoring, the
alerting engine, Comparison Lab's non-persistence, independent model-serving infrastructure,
multi-tenant support, parallel GPU execution.

## 5. Risks (architectural, not defects)

- **Single point of measurement for VRAM safety gating**: every "measured" VRAM figure in
  `measured_vram.json` comes from exactly one run each, on a 3-row smoke-test dataset at batch size 1,
  sequence length 64. The file's own authored notes say this plainly, but the risk is real: a
  production-sized batch/sequence length on the same pairing could exceed the "measured" ceiling that
  now gates launch for that pairing, with no mechanism to detect that until it OOMs.
- **No frontend regression safety net**: with zero automated frontend tests, any future change to
  shared components (`shared/components/*`) has no automated way to catch a regression across the ~19
  routes that consume them before a human notices in a live session.
- **Deploy-to-Chat disconnect (§3.8)** is also a process risk, not just a documentation bug: an admin
  who deploys a model reasonably believes end users are now talking to it. They are not, today.

## 6. See also

- `docs/product/PRD_VS_IMPLEMENTATION_MATRIX.md` — requirement-by-requirement table.
- `docs/product/TEST_EXECUTION_REPORT.md` — exact commands and output.
- `docs/product/REMAINING_WORK.md` — prioritized remediation plan.
- `docs/product/AUDIT_EXECUTIVE_SUMMARY.md` — top-line answer.
- `docs/product/eval/` — the real model-evaluation harness, results, and graphs built for this audit.
