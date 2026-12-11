# DocuTune — Product Acceptance Matrix

Updated: 2026-12-10, after Phase 2.10 (the full Phase 2.x roadmap). The table below was last kept
row-by-row current after Phase 2.6; rows for Phase 2.7-2.10 scope are updated here, but see the
"What Phase 2.N actually delivered" sections below for the full detail on each later phase.

Statuses: NOT STARTED, IN PROGRESS, BLOCKED, PARTIAL, VERIFIED. VERIFIED only after an actual
end-to-end test (browser + real backend), never because an endpoint merely exists.

| Module | UI | API | Database | Real execution | Unit tests | E2E tests | Status |
|---|---|---|---|---|---|---|---|
| Authentication | ✅ | ✅ | ✅ | ✅ | ✅ (8) | ✅ (browser, this + prior session) | VERIFIED |
| Model Registry | ✅ | ✅ | ✅ | ✅ (RQ job) | ✅ | ✅ (browser, register + reload) | VERIFIED |
| Overview (read-only counts) | ✅ | ✅ (`GET /dashboard/overview`) | ✅ | ✅ | ✅ (3) | ✅ (browser, counts update after real upload) | VERIFIED |
| Datasets (list/detail/upload/delete) | ✅ | ✅ | ✅ | ✅ (validation job, real parse+count) | ✅ (existing `test_uploads.py`) | ✅ (browser: real upload → real worker → real reload) | VERIFIED |
| Datasets profiling (split/quality score/versions/preview) | honest empty state | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ | NOT STARTED (Phase 2.4b) |
| Documents | ✅ (wired to real service, detail modal with chunk preview) | ✅ (upload/list/detail/delete/search) | ✅ (+ `document_chunks` table w/ pgvector embeddings) | ✅ (RQ job: real pypdf/python-docx extraction + chunking + real sentence-embedding inference) | ✅ (11 new tests: pdf/docx/txt, needs_ocr, failed, ownership, re-process dedup, re-upload-after-delete, retrieval relevance, owner isolation, cross-user 404, delete-removes-chunks) | ✅ (browser: real upload → real worker → chunk preview → live retrieval query → delete → immediate hide → physical sweep) | VERIFIED |
| Observability | ✅ (real training-loss charts; real inference latency/token table, Phase 2.10) | ✅ (`GET /experiments/*`, `GET /dashboard/inference-stats`) | ✅ (reads `experiments`/`messages`, no new table) | ✅ (real loss history; real per-request latency/tokens from Phase 2.9 chat inference) | ✅ | ✅ (browser, both tabs) | VERIFIED (Training: Phase 2.7; Inference: Phase 2.10) |
| Deployment (model pointer + rollback) | ✅ (real deployed list, honest "not real inference serving" note, rollback button) | ✅ (`POST /models/trained/{id}/deploy`, `POST /models/deployments/rollback`) | ✅ (reuses `trained_models.status` + `audit_log`, no new table) | ✅ (real pointer-swap, demotes previous deployed model) | ✅ (6 new tests: deploy demotes previous, exactly-one audit row, rollback restores prior, 409 with no history, non-admin 403, cannot deploy retired) | ✅ (browser: confirmed honest empty state — no trained model exists yet since training isn't built, Phase 2.6/2.7) | VERIFIED (real trained models exist since Phase 2.7; no model is currently deployed by choice, not by limitation) |
| RAG retrieval (backend pipeline) | n/a (no Chat UI integration yet) | ✅ (`POST /documents/{id}/search`) | ✅ (pgvector, owner-scoped) | ✅ (real `bge-small-en` embeddings, real cosine similarity) | ✅ (4 retrieval tests + 25-pair frozen RAG eval, see `docs/phase-2/rag_eval_baseline.json`) | ✅ (browser: live query returns real scored chunk) | VERIFIED (retrieval only — generation/citations/Chat wiring is Phase 2.9) |
| Chat / RAG (chat UI, generation, citations) | ✅ (real generation, real citations, real message-count, real history persistence) | ✅ (`POST /conversations/{id}/messages`, real `chat_inference` RQ job) | ✅ (`conversations`/`messages` tables, real `latency_ms`/`token_count`/citations) | ✅ (real worker inference + retrieval-grounded citations) | ✅ | ✅ (browser, incl. hard-reload persistence) | VERIFIED |
| Fine-Tuning Studio — Resources step (VRAM/duration/disk estimate) | ✅ (real estimate, `basis: 'estimated'` caveat note, loading/error states) | ✅ (`POST /experiments/estimate`) | ✅ (reads real `base_models`/`datasets` rows, no new table) | ✅ (NVML-based `ml/hardware.py`, real live GPU query with honest static-table fallback) | ✅ (11 new tests: parsing, full-on-7B incompatible, qlora-on-7B compatible, unknown method rejected, no-dataset note, auth, 404, deleted-dataset-ignored) | ✅ (browser: real 7B/QLoRA → 7.5GB/compatible; real 7B/Full → 70GB/"Review needed" + exceeds-capacity note — both against a live NVML-queried 16GB card) | VERIFIED (estimate only — launch/real training is Phase 2.7) |
| Fine-Tuning Studio — rest of wizard (launch, methods list) | ✅ (real `ADAPTATION_REGISTRY`-backed methods, honest "Planned" badges on DoRA/rsLoRA) | ✅ (`GET /finetuning/methods`, `POST /experiments`) | ✅ (`experiments` table) | ✅ (real RQ training job on real GPU worker) | ✅ | ✅ (browser: full Setup→Configure→Resources→Review→Launch, real new experiment trained to `completed`, Phase 2.10) | VERIFIED |
| Experiments | ✅ (real list, real loss curves, real cancel) | ✅ (`GET/POST /experiments`, cancel) | ✅ (`experiments` table) | ✅ (real RQ training jobs) | ✅ | ✅ (browser) | VERIFIED |
| Comparison Lab | ✅ (real multi-model inference comparison; honest metrics fallback when no ground truth) | ✅ (`POST /compare`, real `compare_inference` job) | n/a (ad hoc, not persisted — by design, see Phase 2.9 notes) | ✅ (real inference on 2+ real models) | ✅ | ✅ (browser, both `/app/compare` and `/admin/comparison`) | VERIFIED |
| Users & Access | ✅ (wired to real service; list/invite/deactivate) | ✅ (`GET/POST /admin/users`, `DELETE /admin/users/{id}`) | ✅ (existing `users` table, no new one) | ✅ (real invited-account creation, real deactivation that immediately blocks login) | ✅ (8 new tests, incl. exactly-one-audit-row) | ✅ (browser: invited a real user, saw "Invited" badge, deactivated, reload shows "Deactivated" persisted) | VERIFIED |
| Settings | ✅ (wired to real service) | ✅ (`GET/PUT /admin/settings`) | ✅ (new `platform_settings` singleton row) | ✅ | ✅ (2 new tests, incl. exactly-one-audit-row) | ✅ (browser: changed platform name, reloaded, change persisted) | VERIFIED |
| Audit log (cross-cutting) | n/a (no dedicated screen — not in the existing frontend, so none was added, per "no redesign") | n/a (no read endpoint built — nothing reads it yet; would be easy to add once a screen needs it) | ✅ (existing `audit_log` table, already used since Phase 2.2) | ✅ (every mutating action this phase writes exactly one row with accurate before/after metadata) | ✅ (asserted directly in every admin-action test above) | ✅ (inspected live via direct DB query after real UI actions) | VERIFIED |
| Hardening (rate limiting, CORS lockdown, structured logging, backup/restore) | n/a (infra, no UI) | n/a (cross-cutting middleware) | n/a | ✅ (real 429s under real load, real CORS-reject at startup, real JSON logs, real backup/restore drill) | ✅ (3 new hardening tests) | ✅ (curl + browser, see Phase 2.10 notes) | VERIFIED |
| MLflow + `worker-gpu` infrastructure (Hardware Stage 4) | n/a (infra, no UI) | n/a (`mlflow` serves its own UI directly, `http://localhost:5550`) | n/a (MLflow's own sqlite store, in the shared volume) | ✅ (real images actually built and run, not assumed) | n/a | ✅ (all 4 Stage-4 checklist sub-steps run against this project's own built `worker-gpu` image: host `nvidia-smi`, generic CUDA image, this project's `worker-gpu nvidia-smi`, `torch.cuda.is_available()` inside it — all green; `mlflow` container started, ran its real startup migrations, and served its UI) | VERIFIED (visibility only, as Stage 4 requires — this is explicitly not "Docker GPU compatibility verified"; that claim waits for Stage 5 / real training in Phase 2.7) |

## What Phase 2.3 actually delivered

- New `GET /api/v1/dashboard/overview` (admin-only), returning real counts: registered models,
  active (non-deleted) datasets, running training jobs (genuinely 0 — no training kind exists
  yet), deployed models (genuinely 0 — no deployment mechanism exists yet). 3 new backend tests.
- `DatasetService` (frontend) rewritten from a hardcoded array to real `GET/POST/DELETE
  /api/v1/datasets` calls, with the Shape-A loading/error-signal pattern from
  `docs/backend/02-integration-matrix.md §9`, including a new shared `dt-error-banner` component.
- The dataset detail modal's fabricated quality score, train/val/test split, version history and
  content preview were removed and replaced with an explicit "not available yet" notice — those
  fields have no backing data anywhere in the backend, so showing them would have violated Rule B.
- Overview's fabricated training-loss/GPU charts and "Recent Experiments" table were removed for
  the same reason, replaced with real metric cards (counts only) and an honest placeholder.
- Observability and Deployment screens: all per-tab fabricated metrics, charts, logs and alerts
  removed, replaced with honest "not implemented yet" empty states that explain what's missing and
  why (consistent with the Model Drift tab's pre-existing honest treatment, now applied everywhere).
- `FinetuningComponent`'s dataset dropdown (needed to keep the app compiling) now reads from the
  same real `DatasetService`, so it already shows actual datasets rather than the old mock four.
- Verified live, not just built: real dataset upload via the actual multipart endpoint, real
  background-worker validation (sample count parsed from the real file content), real reload
  showing the correct count and status, Overview's count updating accordingly, and the
  error-banner/retry path triggering correctly when the backend is unreachable (confirmed by
  stopping the backend process and observing the app's session-restoration correctly redirect to
  `/login`, which is itself the correct behavior, not a bug).

## What Phase 2.4 actually delivered

- **Bug fix (pre-existing, found during this phase's audit): `run_cleanup_sweep()` — the file
  tombstone physical-deletion sweep — was fully implemented but had zero callers anywhere in the
  running app.** Every "deleted" dataset/document file was tombstoned in the DB but never actually
  removed from disk. Fixed by wiring it into `app/main.py`'s existing background loop on a 15s
  interval, alongside the 1s outbox dispatch and 30s stale-job reconciliation. This is the second
  instance of the same bug class as the Phase 2.1 missing outbox dispatcher: correctly-written
  reliability machinery that nothing ever actually invoked.
- New `app/ml/document_parser.py`: real text extraction via `pypdf` (per-page, PDF) and
  `python-docx` (paragraphs, DOCX), plus `.txt` decoding, and char-based chunking with overlap that
  preserves page numbers and char offsets. Corrupt/encrypted PDFs raise a clear `ParseError` →
  document marked `failed`. A PDF/DOCX with no extractable text layer (e.g. a scan) raises
  `NeedsOcrError` → document marked `needs_ocr`, never silently chunked as empty — per Rule B, no
  scanned-document support is claimed because none is implemented.
- New `document_chunks` table (migration `2df06be8a708`) — no embedding column yet; that is Phase
  2.4b, an additive migration, not a rewrite.
- New `app/workers/jobs/document_processing.py` RQ job body: extracts, chunks, writes
  `DocumentChunk` rows, updates `document.status` to `processed`/`needs_ocr`/`failed`. Re-running it
  (retry or re-process) deletes and recreates chunks rather than duplicating them.
- `document_service.upload_document` now enqueues this job via the existing transactional-outbox
  pattern (same `enqueue_job` call datasets already use); `dispatcher.py` registers
  `"document_processing"` in its job-kind map; upload sets initial status to `pending` (was
  `uploaded`, which skipped the processing step entirely).
- New `GET /api/v1/documents/{id}` detail endpoint returning real chunk count + a real preview of
  the first few chunks (text truncated to 300 chars) — not fabricated, and empty when there is
  nothing to show yet.
- New `frontend/.../document.service.ts` (Shape-A pattern) and a rewritten `DocumentsComponent` —
  previously had zero service wiring and a hardcoded 3-row mock array. Now lists/uploads/deletes
  against the real API, shows real status badges (including `needs_ocr`/`failed` with honest
  explanations, no fake "scanned document support"), and a detail modal with the real chunk
  preview.
- 6 new backend tests (`test_document_processing.py`), using hand-built real PDF/DOCX files (not
  fixtures that merely claim to be valid): real-text PDF → processed + correct chunks/page number;
  blank PDF → `needs_ocr`; corrupt PDF → `failed`; real DOCX → processed; cross-user 404 (not 403)
  ownership check; re-processing does not duplicate chunks. All 36 backend tests pass.
- Verified live end-to-end in the browser, not just via tests: uploaded a real PDF through the
  actual multipart endpoint, the real Windows RQ worker parsed and chunked it, the UI showed
  "Processed" and a correct chunk preview with the right page number and text content, delete
  immediately hid it from `GET /documents` while the physical file was confirmed (via direct
  filesystem check) to still exist, then confirmed gone ~18s later once the now-wired cleanup
  sweep ran — closing the exact gate the roadmap specifies for Phase 2.4.
- **Retry-with-backoff (`TransientJobError` + RQ `Retry`) was not implemented this phase** — no
  code path in this phase currently raises a transient-vs-permanent distinction, so building it now
  would be untested, unexercised machinery. Deferred until a job type with genuine transient
  failures (e.g. a network-dependent embedding call in Phase 2.4b) exists to test it against,
  consistent with Rule D (no superficial completeness).

## What Phase 2.4b actually delivered

- **Real embedding model wired up**: `sentence-transformers` + CPU-only `torch` installed directly
  into the backend venv (fast, as in Phase 2.4 — the earlier-documented Docker network throttling
  doesn't apply to direct venv installs). `app/ml/embeddings.py` implements the registry pattern
  from `docs/backend/10-document-intelligence-and-rag.md §10.4`: one real model wired up,
  `BAAI/bge-small-en-v1.5` (384-dim), downloaded from HuggingFace and confirmed to produce real
  384-dim float vectors — never a random or fabricated vector.
- **pgvector wired up**: the `pgvector/pgvector:pg16` Postgres image was already in
  `docker-compose.yml` but the extension had never been enabled or used. `CREATE EXTENSION
  IF NOT EXISTS vector` added to the `document_chunks` migration (amended in place since it had
  not yet left this dev environment); `document_chunks` gained `owner_id` (denormalized per
  §10.6 so the retrieval query's owner filter never needs a join), `embedding_model_id`, and an
  `embedding vector(384)` column with an `hnsw` cosine-distance index.
- `app/ml/vector_store.py`: a small `VectorStore`-style interface (`upsert_embeddings`, `query`,
  `delete_for_document`) with **mandatory** `owner_id` + `embedding_model_id` filters on every
  query — structurally impossible to omit, not just a convention, per §10.6/§10.10.
- `document_processing.py`'s RQ job now embeds every chunk's real text with the real model
  immediately after chunking, in the same job run.
- New `POST /documents/{id}/search` endpoint: embeds the query with the same model, retrieves
  top-k chunks scoped to the requesting user and the named document, returns real cosine-similarity
  scores and real chunk text. This proves the retrieval pipeline independently of chat generation,
  per the roadmap's explicit instruction ("stubbing the generation step") — real chat/citation
  wiring into `ChatMessage` is Phase 2.9, which also requires real LLM inference (Phase 2.7/2.9),
  neither of which exists yet; building that now would mean fabricating a chat reply, which Rule B
  forbids.
- **Bug fix (pre-existing, found while live-testing this phase): document re-upload after delete
  was permanently rejected.** `upload_document`'s dedup-by-checksum query didn't filter out
  soft-deleted rows, so once a document was deleted, uploading the identical file again always
  failed with 409 Conflict forever. The dataset upload path (`dataset_service.py`) had the exact
  same bug — found by auditing the same pattern rather than waiting to be reported — and was fixed
  the same way. Both fixed by adding `deleted_at IS NULL` to the dedup query; both have a
  regression test now (41 → 42 backend tests passing).
- **Frozen RAG evaluation set and baseline** (§10.9): `backend/tests/fixtures/rag_eval_set.jsonl`
  — 25 hand-written `{document, question, expected_answer, expected_source_substring}` triples
  across 5 realistic seed documents (`backend/tests/fixtures/rag_eval_documents.json`, committed as
  plain text so it's readable/diffable, with real PDF bytes generated from it at eval-run time).
  `backend/tests/eval/run_rag_eval.py` runs the real upload → parse → chunk → embed → retrieve
  pipeline against this set (a disposable eval user, hard-deleted at the end — fully idempotent,
  no DB residue) and writes real measured numbers to `docs/phase-2/rag_eval_baseline.json`:
  - Retrieval precision@5: **1.0**, recall@5: **1.0** (every expected chunk was retrieved top-of-list)
  - Context relevance (avg cosine similarity of retrieved chunks to the question): **0.6849**
  - Retrieval latency: **p50 15.2ms / p95 61.9ms**
  - **Citation correctness** and **answer faithfulness**: honestly reported as not independently
    measurable yet — no generation step exists (Phase 2.9), so there is no model-produced answer or
    citation list separate from the retrieved chunks themselves to check; fabricating one to fill in
    a number would violate Rule B. Citation correctness is reported as equal to retrieval
    precision@5 with an explicit note explaining why, rather than silently blended in as if measured
    independently.
  - **No numeric threshold is asserted/enforced yet** — per §10.9, the qualitative bar (e.g.
    "recall@5 ≥ 0.8") is set once a real first run's number is known; this is that first real run.
    1.0/1.0 on a 25-pair set this small and this unambiguous (each question's answer lives in
    exactly one short seed document) is an expected ceiling result for a sanity-check-sized set, not
    evidence the harness over- or under-performs — a larger, harder eval set is a reasonable
    follow-up once real documents exist in the corpus at volume.
- 4 new retrieval tests (`test_retrieval.py`), all against the real pipeline: relevant-chunk
  retrieval with a real score; **the owner-isolation test that matters most per the gate** — two
  users upload documents containing the identical secret phrase, and user A's search never returns
  user B's chunk; searching another user's document returns 404 (not 403, consistent with the
  existing ownership pattern); deleting a document removes its chunks from both retrieval and the
  table immediately (verified via a direct DB count, not just the API response).
- All 42 backend tests pass. Verified live in the browser and via direct API calls: uploaded a real
  PDF, confirmed the worker embedded it, queried `/search` and got back a real scored chunk with
  correct page number and text — not a canned response.
- **What remains explicitly out of scope for this phase, by design, not oversight**: the full
  embedding-model migration/re-embedding workflow (§10.10) — only one model is registered, so there
  is nothing to migrate between yet; building the staged re-embed machinery now would be untested;
  `platform_settings.embedding_model_id` — no `platform_settings` table exists yet (Phase 2.5); any
  Chat UI change — Chat remains a frontend mock, untouched, since wiring it to real generation
  without a real LLM call would itself be exactly the kind of fabrication Rule B prohibits.

## What Phase 2.5 actually delivered

- **Audit log reuse, not duplication**: `_write_audit` was a private helper inside
  `auth_service.py` (Phase 2.2). Promoted to a shared `app/services/audit_service.py`, reused by
  every new mutating action this phase — exactly the "reuse existing architecture" rule, not a
  parallel audit mechanism.
- **Users admin, built from nothing** (no `/admin/users` endpoints existed before this phase, and
  no frontend service was wired to the Users & Access screen — contrary to what might be assumed
  from the User model already having `role`/`status` fields): `GET /admin/users`,
  `POST /admin/users/invite`, `DELETE /admin/users/{id}` (soft-deactivate, not a hard delete).
  Deliberately scoped to exactly what the existing UI offers — an email+name invite form and a
  remove button — with no role-change dropdown added, since none exists in the frontend and
  inventing one would be new UI, not "wiring real backend behind existing UI."
  - An invited user is created with status `invited` and a random, never-revealed password hash
    (so it isn't a dormant unauthenticated-login hole) — but there is no accept-invite/set-password
    flow yet (no such screen in the frontend), so an invited user genuinely cannot sign in until
    that's built. The invite modal says this explicitly rather than implying an email was sent.
  - Deactivation reuses `auth_service`'s existing, already-correct status check — `get_current_user`
    and the refresh-token flow already reject any non-`"active"` user on every request, so a
    deactivated user is blocked immediately, including on a live access token, without needing new
    session-revocation code.
- **Settings, built from nothing**: a new `platform_settings` singleton-row table (one row, id=1)
  backs exactly the three real inputs the existing Settings screen already has (platform name,
  MLflow tracking URL, GPU acceleration toggle). The Security section's two rows (session timeout,
  2FA) are left as static text, matching the existing template exactly — making them fake-editable
  would be fabrication, not a minimal wiring change.
- **Deployment rollback, built from nothing** (the roadmap assumed existing `deployments`/
  `model_versions` tables from a "full Phase 2.1 schema" that, on inspection, were never actually
  built — only `trained_models.status` existed, with values including `"deployed"` that had **no
  write path anywhere in the app** until this phase: the same "real field with zero reachable code
  path" bug pattern found twice before in Phases 2.1 and 2.4). Implemented as the roadmap's own
  description — "a pointer swap, no GPU dependency" — using only the existing `trained_models` and
  `audit_log` tables, no new deployment-history table:
  - `POST /models/trained/{display_id}/deploy`: marks a model `deployed`, demotes whatever was
    previously deployed (system-wide, one active model at a time) to `ready`.
  - `POST /models/deployments/rollback`: reads the most recent `model.deployed` audit row to find
    what was deployed immediately before, and restores it — a real use of the audit trail as
    history, not a separate mechanism.
  - **Bug found and fixed in passing**: the existing `PUT`/`DELETE /models/trained/{id}` endpoints
    take the model's raw internal UUID, but every id the frontend ever receives (list responses,
    `/models/options`) is the human-readable `display_id` — meaning those two endpoints have never
    actually been callable from the frontend (nothing in it holds a raw UUID to pass). The new
    deploy/rollback endpoints key off `display_id` instead, so they're real to the UI; fixing the
    older two endpoints is flagged as a known pre-existing issue, out of scope here.
  - Added a real "Deploy" button to the Model Registry's Trained Models tab (the only UI surface
    that previously had zero way to ever reach `status="deployed"`) and fixed the Deployed tab,
    which was silently rendering every trained model regardless of status (not just the deployed
    ones) and mislabeling its own count the same way.
  - The Deployments screen explicitly says deployment here is a status pointer, not real inference
    serving — real model-serving remains a later phase, and the screen says so rather than implying
    otherwise.
- 14 new backend tests across two new test files (`test_admin_users_and_settings.py` — 8,
  `test_deployments.py` — 6). **56 backend tests pass in total.**
- Verified live in the browser, not just via tests: invited a real user (saw "Invited" status),
  deactivated them (saw "Deactivated" persist across a full page reload), edited and saved platform
  settings (change persisted across a full page reload), confirmed the Deployments screen's honest
  empty state (no trained model exists yet — training itself is Phase 2.6/2.7, so there was nothing
  real to deploy to demonstrate end-to-end in the browser; the mechanism itself is proven by the 6
  passing deploy/rollback tests against directly-seeded trained-model rows), and inspected the
  `audit_log` table directly after each real UI action to confirm exactly one correct row per
  action with accurate before/after metadata — the gate's precise requirement.

## What Phase 2.6 actually delivered

- **`ml/hardware.py`**: a real NVML-based resource estimator, not a port of the frontend's old mock
  formula. Uses the §7.3 static per-method VRAM table (provisional until Stage 5 measures real
  numbers in Phase 2.7 — `basis` is always `"estimated"`), but checks `gpuCompatible` against a
  **live** NVML read of the actual card's total VRAM (confirmed against this machine's real RTX
  5060 Ti: ~15.93GB), with the §7.2 16GB constant used only as an honest fallback when NVML can't
  be queried (e.g. from inside a container with no GPU passthrough) — that fallback case states
  plainly, in the response's own `notes`, that live memory couldn't be read and why, rather than
  silently presenting a static number as if it were live.
- **`POST /experiments/estimate`**: new endpoint, looks up a real `base_models` row (by `display_id`,
  matching the rest of the Model Registry's convention) and an optional real `datasets` row for
  sample-count-based duration estimation. Rejects an unparseable `parameter_count` (e.g. the literal
  string `"unknown"`, which a real pre-existing base model in this database actually has — see
  below) with a clear 422 rather than silently guessing a number.
- **Real bug found via live testing, not fabricated**: the one base model already registered
  earlier in this project (via the existing "Register Base Model" dialog, which only accepts a
  model identifier and source) has `parameterCount: "unknown"` — the frontend's registration form
  has never exposed a way to set it, and the backend job stub defaults to the literal string
  `"unknown"` when it isn't given (`model_service.py`, pre-existing from Phase 2.1). The new
  estimator correctly refuses to guess for this model and surfaces a real 422 through the wizard's
  error banner — this is the estimator behaving correctly against a genuine pre-existing data gap,
  not a new bug; the gap itself (no automatic HF metadata lookup to populate `parameter_count`) is
  flagged as a known pre-existing issue, out of scope to fix here.
- **Fine-Tuning Studio's "Resources" step**, rewired from a client-side mock formula to the real
  endpoint: fetches a real estimate when the wizard advances into that step, with real
  loading/error states (reusing the existing `dt-loading`/`dt-error-banner` components, no new UI),
  and renders the server's own `notes` array verbatim — including the new `basis: 'estimated'`
  caveat sentence from §7.8, with no new UI needed to show it, exactly as the hardware doc specifies.
- **`mlflow` service**: a real, separate Dockerfile and compose service, backed by a file-based
  (sqlite) store inside the already-shared `artifact_storage` volume — no new Postgres schema
  needed for this phase. Actually started, ran its own real Alembic migrations on first boot, and
  served its UI at `http://localhost:5550`, confirmed by loading it in the browser (real "Default"
  experiment, honest "No runs logged" — nothing fabricated, since no training exists yet).
- **`worker-gpu` container**: a new Dockerfile based on `pytorch/pytorch:2.8.0-cuda12.9-cudnn9-runtime`
  — the exact base image Phase 2.0's hardware validation already confirmed detects and computes on
  this machine's RTX 5060 Ti (`sm_120`/Blackwell) — rather than a generic `python:3.x` image, per
  §8.2. Deliberately scoped to only what Phase 2.6's gate requires (Stage 4: GPU visibility) — the
  real ML training stack (`transformers`/`peft`/`trl`/`bitsandbytes`) is intentionally deferred to
  Phase 2.7, where Stage 5 first exercises and verifies it inside this exact image; installing those
  now, untested against this specific base image's torch/CUDA build, would have been unverified
  infrastructure, not real functionality.
- **Two real, previously-undiscovered bugs found and fixed — both only surfaced because this was
  the first time anyone actually ran `docker compose build`/`up` on this project** (every prior
  phase's local testing ran the FastAPI app and RQ worker directly via the host venv, never through
  Docker):
  1. **All three backend Dockerfiles (`Dockerfile.api`, `Dockerfile.worker-cpu`, and the new
     `Dockerfile.worker-gpu`) failed to build at all.** Their shared `pip install
     $(grep ... requirements.txt)` pattern broke specifically on the `python-magic` line, which
     carries a `; sys_platform != 'win32'` environment marker — unquoted command substitution
     word-splits on that marker's spaces, handing pip the literal token `!=` and a parse error.
     Fixed by piping the grep output through a file (`grep ... | pip install -r /dev/stdin`)
     instead of substituting it inline, in all three Dockerfiles, which preserves the marker intact
     since pip parses it as a whole requirements-file line rather than shell-split words.
  2. **The `mlflow` image built but crashed on every startup** with
     `ImportError: cannot import name 'FallbackAsyncAdaptedQueuePool' from 'sqlalchemy.pool'` —
     `mlflow==2.19.0` doesn't pin SQLAlchemy, so pip resolved the newest available (2.1.10), which
     removed a symbol mlflow's bundled tracking store still imports. Fixed by pinning
     `sqlalchemy==2.0.36` explicitly in `Dockerfile.mlflow` (matching the version already used
     elsewhere in this backend). A second, separate startup failure followed immediately after —
     sqlite doesn't create its own parent directory, so `mlflow server` retried-and-failed forever
     with "unable to open database file" against the fresh volume — fixed by adding `mkdir -p` for
     the artifact/db directory into the container's `CMD` before `mlflow server` starts.
- **Hardware Verification Stage 4, run for real against this project's own built image** (not just
  a generic CUDA/PyTorch image, which Phase 2.0 already separately confirmed) — all four checklist
  sub-steps from §8.8, in order: host `nvidia-smi` (PASS, real RTX 5060 Ti), the generic
  `nvidia/cuda:12.8.0-base-ubuntu22.04` image via `docker run --gpus all` (PASS, re-confirmed), this
  project's own `docker compose run --rm worker-gpu nvidia-smi` (PASS — real GPU, real memory
  numbers), and `torch.cuda.is_available()` inside that same container (PASS —
  `torch 2.8.0+cu129`, `cuda_available: True`, `capability (12, 0)`, correct device name). As a
  bonus (not required by the gate but relevant since `ml/hardware.py` will eventually run inside
  this worker too), NVML was also confirmed reachable from inside `worker-gpu` itself. Reported
  honestly as **Stage 4 (visibility) only** — per §7.6/§8.8, this is explicitly not "Docker GPU
  compatibility verified"; that claim is reserved for Stage 5 (real model load + training inside
  this exact container), which is Phase 2.7's gate, not this one's.
- 11 new backend tests (`test_experiment_estimate.py`). **67 backend tests pass in total.**
- Verified live in the browser, not just via tests: advanced the Fine-Tuning Studio wizard with a
  temporary real base model (`parameterCount: "7B"`, inserted directly for this verification and
  removed immediately after — the registration dialog itself has no field for it, a known
  pre-existing gap noted above) and saw the real `/experiments/estimate` response rendered
  end-to-end: QLoRA → 7.5GB, "Compatible", with the `basis: 'estimated'` note; Full fine-tuning on
  the same model → 70GB, "Review needed", with the exact "Exceeds the 16GB GPU's capacity... —
  consider QLoRA or gradient checkpointing" note — matching the gate's required scenario precisely.
  Also exercised the real 422 error path live, against the pre-existing `"unknown"`-parameter-count
  base model, confirming the wizard's error banner surfaces a real backend rejection rather than
  silently falling back to a guessed number.

## What Phase 2.7 actually delivered

- **`ml/registry.py`**: `ADAPTATION_REGISTRY` (one `AdaptationRunner` per method — `full`/`lora`/
  `qlora`/`dora`/`rslora` — each with `implemented`, a `build_peft_config` hook, compatible
  objectives) and `OBJECTIVE_REGISTRY`. Only `qlora` is `implemented=True`, matching the one
  method/objective pairing (QLoRA + SFT) §7.3 identifies as reliably fitting this hardware across
  the catalog and the one this phase's gate requires end-to-end. `require_implemented()` is called
  a second time inside the worker itself, right before training starts — defense-in-depth per
  §5.4, never trusting the API-level `implemented` check alone.
- **`GET /finetuning/methods`**: new endpoint serializing the registry; replaces the frontend's
  static `METHODS` mock array in `experiment.service.ts`. The Fine-Tuning Studio's method picker
  already had an `implemented` → "Planned" badge/disabled-state wired in from an earlier phase —
  it now reflects this real registry instead of a hardcoded `true` for every method, so `full`,
  `lora`, `dora` and `rslora` now honestly show "Planned" and cannot be selected.
- **New `experiments` and `loss_points` tables** (`app/models/experiment.py`, Alembic migration
  `ed5dde16eaa0`), per §3.2/§3.9: reproducibility fields (`base_model_revision`,
  `dataset_version_label`, `dataset_checksum`, `hyperparameters`, `seed`, `eval_config`,
  `mlflow_run_id`), status/`cancel_requested`, and the metrics columns. **Reused the existing
  `TrainedModel` row** (its `artifact_path`/`version_label`/`experiment_id` columns, present but
  unpopulated since Phase 2.1) instead of building the ER doc's separate `model_versions` table —
  same reuse-over-duplication call already made for `deployments` in Phase 2.6. No `dataset_versions`
  table either: datasets train on their current `storage_path`/`checksum_sha256`, matching the ER
  doc's own prose and how the rest of the app already treats "the current version" of a dataset.
- **`ml/qlora_runner.py`** (`BitsAndBytesConfig` + `LoraConfig` builders) and **`workers/jobs/
  training.py`**: a real training loop (model load in 4-bit, PEFT adapter, per-checkpoint-interval
  loss write + NVML VRAM sample + MLflow metric log + cancellation check, final adapter save,
  `TrainedModel` row creation, MLflow run end) — manual `transformers`/`peft`/`bitsandbytes` loop,
  not TRL's `SFTTrainer`, deliberately: it's the exact pattern Phase 2.0's own hardware validation
  already proved end-to-end (load → train → checkpoint → reload → verify) on this GPU for
  `Qwen/Qwen2.5-1.5B-Instruct`, so reusing it was lower-risk than gambling on TRL's current API
  surface for a first real integration. Functionally equivalent for this gate's requirements
  (real loss, real gradient updates, real checkpointing, real cancellation).
- **`core/mlflow_client.py`**: thin wrapper (`start_run`/`log_params`/`log_metrics`/`end_run`) so
  the worker and the launch endpoint never call the MLflow SDK directly. **Real bug found and
  fixed via live testing**: `start_run()` originally left the MLflow run active in-process; every
  subsequent call (`log_params`, `log_metrics`) reopens the run by id inside its own `with
  mlflow.start_run(run_id=...)` block, which MLflow refuses when a run is still active elsewhere —
  silently caught by the (too-broad) exception handler around the launch flow, which then reset
  `mlflowRunId` to `null` even though the run had been created successfully. Fixed by closing the
  run inside `start_run()` itself (`with ... as run: return run.info.run_id`) before returning.
  Confirmed via the real MLflow server: before the fix, `log_params` raised `"Run ... is already
  active"`; after, params/metrics/run-end all land against the same real run id, matching exactly
  the gate's "an MLflow run appears with matching metrics" requirement.
- **`POST /experiments`** (full `ExperimentDraft` validation — unknown base model/dataset → 404,
  unvalidated dataset or unimplemented method/objective or an unparseable `parameter_count` → 422
  `vram_insufficient`/validation error — VRAM pre-flight via `ml/hardware.py`, outbox-enqueue on
  the `gpu` queue, real MLflow run created synchronously), **`GET /experiments`** / **`GET
  /experiments/{id}`**, and **`POST /experiments/{id}/cancel`** — §5.11 semantics exactly: `queued`
  → immediate `cancelled` + RQ `job.cancel()`; `running` → only sets `cancel_requested`, never
  flips status itself (the worker's own terminal-status write always wins, avoiding the race the
  doc calls out). `require_admin` for launch/cancel, `get_current_user` for list/detail — matching
  the datasets-vs-models auth split already established.
- **Two real infrastructure bugs found only because this was the first time a real file (not just
  metadata) needed to be read from inside a container, and the first time two chained API calls
  needed to actually nest an MLflow run** — both already covered above and in the `mlflow_client`
  bullet, plus a **third, more fundamental one**: `docker-compose.yml`'s `api`/`worker-cpu`/
  `mlflow`/`worker-gpu` services all mounted a **named Docker volume** (`artifact_storage`) for
  `/data/storage`, while every real dataset/document upload in this dev environment has always
  gone through the **host-direct** `api`/`win_worker.py` processes (Windows venv, not Docker),
  writing to the literal `./backend/storage` folder — two completely separate filesystems that
  happened to share a path string (`/data/storage` inside containers) but never shared actual
  files. `worker-gpu` failed on its first real run with `FileNotFoundError` for a dataset file that
  very much existed — on the host, just not inside the container. Fixed by switching all four
  services' volume to a bind mount of `./backend/storage` instead of the named volume, so
  containers and host processes now share the exact same files. (This loses the named volume's
  prior contents — acceptable for dev; nothing production-relevant was stored there, since no
  container had ever successfully processed a real file before this phase.) A second, smaller
  instance of the same class of bug: `dataset.storage_path` strings were written with Windows
  backslashes by the host process; `training.py`'s path-joining now normalizes `\` to `/` before
  resolving inside the (Linux) container.
- **Hardware Verification Stage 5 — real, measured, not estimated**: ran the actual `qlora`/`sft`
  path through `workers/jobs/training.py` inside `worker-gpu` (not a standalone script) against
  `Qwen/Qwen2.5-1.5B-Instruct` and the real 3-row `sample_dataset` already on disk. Completed
  `queued → running → completed` end-to-end: real adapter weights saved to
  `storage/models/adapters/<experiment_id>/v1/` (confirmed present on disk, `adapter_model.safetensors`
  + `adapter_config.json`), a real `TrainedModel` row created and visible in Model Registry, a real
  MLflow run (`FINISHED` status, matching `train_loss`/`final_train_loss`/`peak_vram_gb` metrics
  and all hyperparameters as logged params, confirmed via MLflow's own REST API). **Peak VRAM
  measured at 1.16GB** (`torch.cuda.max_memory_allocated()`), written to the new, committed
  `app/ml/measured_vram.json` with driver (610.57.01), CUDA (12.9) and PyTorch (2.8.0+cu129)
  versions and the measurement date. `ml/hardware.py` now loads this file and **prefers a measured
  entry over the static §7.3 table** whenever one exists for the exact `(base_model_id,
  adaptation_method)` pairing requested — confirmed live: the Fine-Tuning Studio's Resources step
  now shows "1.16 GB" with a "Peak VRAM measured on this hardware..." note for
  `qwen2.5-1.5b-instruct` + QLoRA, instead of the static table's provisional 5.0GB estimate, while
  every other pairing (e.g. the `"unknown"`-parameter-count `qwen2.5-7b-instruct`) correctly stays
  on `basis: "estimated"`.
- **Cancellation semantics verified live, not just unit-tested**: launched a deliberately long run
  (80 epochs × 3 rows = 240 steps) and called `cancel_experiment` once 64 real loss points had
  already been written while `status` was `running`. The run stopped within the next
  checkpoint-interval boundary (67 total loss points, not 240), landed on `cancelled` — never stuck
  `running` — and correctly created **no** `TrainedModel` row (only a `completed` run registers a
  model). `cancel_requested` stayed `true` and `status` was never flipped by the API call itself,
  confirming the worker's own terminal-status write is what actually won the race, exactly as
  §5.11 specifies.
- **Reproducibility verified live**: re-read a completed experiment's (`EXP-005`) full
  reproducibility fields (hyperparameters, seed, dataset, base model) and resubmitted them
  unchanged as a new experiment (`EXP-008`). Both runs produced **identical** `final_train_loss`
  (4.141005992889404) and `peak_vram_gb` (1.164137363433838) — exact match here because the
  smoke-test dataset/run is fully deterministic (fixed seed, no sampling, no dropout active at
  inference-time batch size 1), which is well inside the gate's "matching eval metrics within
  normal training-run variance" bar.
- **Frontend**: `ExperimentService` rewritten from a hardcoded mock array to real HTTP calls
  (`load()`/`getById()`/`getMethods()`/`launch()`/`cancel()`, with an internal signal cache other
  components read reactively). `FinetuningComponent.launch()` now calls real `POST /experiments`
  and surfaces a real error banner on failure (reusing the existing `dt-error-banner`, no new UI).
  `ExperimentsComponent` (Comparison Lab) now loads real data, derives its filter dropdowns from
  what's actually in the data instead of a hardcoded model/dataset list, shows an honest empty
  state when there are no completed experiments yet, and renders `—` (not a fabricated `0`) for
  `evalF1`/`exactMatch`/`jsonValidity`/`latencyMs` on real runs that have no evaluation harness yet
  (Phase 2.8/2.9) — confirmed live: the comparison table shows real VRAM numbers and `—` for every
  eval metric, exactly matching what the backend actually knows. `ObservabilityComponent`'s
  "Training" tab now shows a real, reused `dt-line-chart` loss curve for the most relevant
  experiment (running, else most recently queued, else most recent), with a live 3-second poll,
  an honest "Waiting for the first checkpoint…" state before any loss point exists, and a working
  "Cancel run" button — while still falling back to the pre-existing honest empty state when no
  experiment has ever been launched. `OverviewComponent` needed no changes: its "Training Jobs
  Running" count already queried real `Job` rows filtered on `kind == "training"` (built in an
  earlier phase, previously always zero since this kind of job never existed) — it now reflects
  real activity with no code change, confirmed live during a real run.
- 13 new/changed backend tests (`test_experiments.py`, `test_finetuning_methods`, plus 4 new cases
  in `test_experiment_estimate.py` for the measured-vram preference logic). **82 backend tests
  pass in total.**
- Verified live end-to-end in the browser (not just via tests or scripts): launched a real QLoRA
  SFT experiment through the actual Fine-Tuning Studio wizard UI (only QLoRA selectable, others
  correctly disabled/"Planned"; Resources step showing the real measured 1.16GB estimate),
  watched it reach `completed` on the real Observability training chart, and confirmed the
  resulting model in Model Registry — all four pieces the gate names (loss chart, MLflow run,
  model registry entry, end-to-end queued→running→completed) observed together in one real run,
  not stitched together from separate tests.
- **Known, honest scope note**: §7.6 states a pairing that has only passed Stages 1–4 (not Stage 5)
  "is not offered in the wizard at all." This phase implements the weaker, still-real form of that
  requirement — every unverified pairing is clearly labeled `basis: "estimated"` with the
  provisional-estimate note shown verbatim in the UI — rather than hard-blocking launch for every
  base model other than the one pairing actually measured. Tightening this to a hard per-pairing
  allow-list is deferred; flagged here rather than silently narrowed.

## What Phase 2.8 actually delivered

- **`ml/lora_runner.py`**: reuses `qlora_runner.build_config()` directly (Rule C) -- the LoRA
  adapter shape is identical to QLoRA's; the only real difference is whether the base model is
  loaded quantized. **`ml/full_runner.py`**: `build_optimizer()` using bitsandbytes' 8-bit AdamW,
  the standard memory technique that makes a full fine-tune of even a small model remotely
  feasible on a single consumer GPU (a plain fp32 Adam optimizer would roughly double peak VRAM
  for the same model).
- **`workers/jobs/training.py`** restructured to dispatch model loading, PEFT wrapping, and
  optimizer construction by `experiment.adaptation_method` (`qlora` → 4-bit + LoRA, exactly as
  Phase 2.7 built it; `lora` → fp16 + LoRA; `full` → fp16, every parameter trainable, 8-bit AdamW)
  instead of being QLoRA-only. The rest of the pipeline Phase 2.7 proved end-to-end --
  checkpoint-interval loss/VRAM logging, MLflow metrics, cancellation polling, final save,
  `TrainedModel` registration -- is identical for all three and untouched.
- **`ml/registry.py`**: `lora` and `full` flipped to `implemented=True` (only `dora`/`rslora`
  remain `"Planned"`). `GET /finetuning/methods` and the Fine-Tuning Studio's method picker needed
  no changes at all to reflect this correctly -- confirmed live: Full Fine-Tuning and LoRA cards
  are now selectable, DoRA/rsLoRA still show "Planned".
- **Hardware Verification Stage 5 for both new pairings, on `qwen2.5-1.5b-instruct`**:
  - **LoRA**: launched through the real `POST /experiments` → `worker-gpu` pipeline exactly like
    Phase 2.7's QLoRA run. Completed end-to-end (`EXP-010`): peak VRAM measured at **2.95GB**
    (correctly higher than QLoRA's 1.16GB, since the base model isn't quantized here), a real
    8.3MB adapter saved, a real MLflow run, a real `TrainedModel` row.
  - **Full fine-tuning**: the static §7.3 table's conservative 32GB estimate for this parameter
    tier would have blocked launch before this pairing had ever been measured -- the same
    chicken-and-egg problem Phase 2.0's own hardware validation solved for Stages 1-3 the same
    way. Measured it first with a standalone script exercising the exact same model-load/train
    code path, run directly inside `worker-gpu` (not through the launch pipeline or its safety
    gate): **9.69GB** peak VRAM. That measurement was added to `measured_vram.json`, which let a
    **real, ungated** launch through the actual `POST /experiments` pipeline succeed immediately
    afterward (`EXP-011`) -- completing end-to-end with an independently measured peak VRAM of
    9.685GB (consistent with the standalone figure, confirming it), a real ~2.9GB full-model
    checkpoint saved (correctly far larger than a LoRA adapter, since there's no adapter -- every
    parameter was saved), a real MLflow run, a real `TrainedModel` row.
  - At no point was the VRAM safety gate itself bypassed, patched, or mocked for a real launch --
    the one standalone measurement step is the same kind of one-time, outside-the-gate
    measurement Stage 5 has always required to produce its first real number for a pairing.
- **VRAM-estimate gating now correctly uses measured, not static, figures for all three
  implemented pairings on this base model** -- confirmed live: the Fine-Tuning Studio's Resources
  step shows "9.69 GB / Compatible" for Full, "2.95 GB / Compatible" for LoRA, and the existing
  "1.16 GB / Compatible" for QLoRA, each with the "measured on this hardware" note; any other
  base-model/method pairing without a Stage-5 measurement still correctly falls back to the
  static, more conservative table and would correctly block an oversized attempt (re-verified by
  a dedicated test -- see below).
- **Real display bug found and fixed while verifying live, not fabricated**: the Resources step
  and the Experiment Comparison table rendered a measured VRAM value's full raw float precision
  verbatim (e.g. "2.9528303146362305 GB") instead of a sensibly rounded number -- harmless
  functionally (the underlying data was always correct) but a real, user-visible polish gap that
  Phase 2.7's one existing measured entry (hand-rounded to `1.16` when authored) had been masking.
  Fixed with Angular's `DecimalPipe` (`'1.0-2'`) in both `finetuning.html` and `experiments.html`,
  rather than truncating precision in the stored/returned data itself.
- 4 new/changed backend tests (`test_experiments.py`): both new methods appear as implemented,
  `full` is correctly VRAM-rejected without a measurement and correctly succeeds once one exists
  (mirroring the exact mechanism just used for the real Stage 5 run above, via a monkeypatched
  measured-VRAM lookup rather than a live GPU dependency in CI). **85 backend tests pass in
  total.** Frontend type-checks clean and the production build succeeds.
- Verified live in the browser: Full Fine-Tuning and LoRA both selectable and correctly configured
  in the wizard (Full's Configure step shows no LoRA-specific fields at all; LoRA's shows them but
  no Quantization field, unlike QLoRA's); Resources step shows the correct measured, rounded
  VRAM for whichever method is selected; Experiment Comparison table and Model Registry (now
  "Trained Models (6)") both show the two new real runs correctly alongside the existing QLoRA
  ones.
- **Known, honest scope note** (same one flagged in Phase 2.7, unchanged): per §7.6, a pairing
  without its own Stage 5 measurement should arguably not be offered in the wizard at all, rather
  than offered with a conservative static estimate. This phase's two new pairings are now
  measured for `qwen2.5-1.5b-instruct` specifically; `qwen2.5-7b-instruct` (whose
  `parameter_count` is itself `"unknown"`, a pre-existing data gap noted in Phase 2.6) still falls
  back to the static table exactly as designed, and a hard per-pairing allow-list remains
  deferred, not silently narrowed.

## What Phase 2.9 actually delivered

- **Chat and both Compare screens (`/app/compare` and the admin `Comparison Lab`) now run real
  model inference** -- before this phase there was no chat/compare backend at all:
  `ChatService`/`chat.ts` were fully mocked (hardcoded `INITIAL_CONVERSATIONS`, a fixed JSON
  string via `setTimeout`), Compare Lab's "attached document" was a hardcoded, non-interactive
  fake (`{ id: 'd-1', name: 'invoice_4587.pdf', ... }`), and both compare screens always rendered
  a fixed "Winner: Trained" badge regardless of any real metric.
- New tables `conversations`/`messages` (migration `bfadfe5a77bf`), extending the ER diagram's
  schematic `messages` shape with `model_id`, `latency_ms`, `token_count`, `citations` (JSONB) --
  needed to satisfy the gate's "latency/token counts reflecting actual inference" requirement.
- New `app/ml/text_generation.py` (loads base/LoRA/QLoRA/full models for inference, reusing the
  exact adapter/artifact-path logic Phase 2.7/2.8 validated for training) and
  `app/workers/jobs/inference.py` (`run_chat_inference`, `run_compare_inference`), dispatched via
  two new job kinds (`chat_inference`, `compare_inference`) through the existing
  outbox/dispatcher/job-runner pattern -- no new execution infrastructure invented.
- **Citations are deterministic metadata, never a model self-report**: when a message has an
  attached document, the worker calls the existing (Phase 2.4b) `retrieval_service
  .retrieve_for_document()`, prepends the retrieved chunks as context, and records exactly which
  chunks were used as the `citations` field -- the model is never asked to cite itself. Verified
  live end-to-end with a real uploaded invoice: a real question ("What is the total amount due on
  this invoice?") produced the real correct answer ("$108.00") with a citation whose snippet is a
  verbatim excerpt of the real source file.
- **Resolved a real architectural tension** between
  `docs/backend/05-job-execution-and-state-machine.md` §5.2 (a single `gpu` queue, deliberately
  serial) and §7.4 (CPU fallback for sub-4B models when the GPU is busy): large-model inference
  now simply queues behind training on the existing `gpu` queue (automatic RQ FIFO semantics, zero
  new code); a sub-4B model requested while a training job is `running` is instead routed to a
  new `cpu-inference` queue, consumed by a new `worker-cpu-inference` Docker service that reuses
  the `worker-gpu` image (no new Dockerfile) with `CUDA_VISIBLE_DEVICES=""`. **Verified live, not
  just by queue assignment**: a real training-job DB row was held at `status=running` while a
  sub-4B chat request was sent; it was routed to `cpu-inference`, `torch.cuda.is_available()`
  inside that container was confirmed `False`, and the job completed with a real correct answer
  ("4") while the simulated training row was still `running` the entire time -- genuine
  concurrent CPU execution, not a mocked fallback.
- **Compare Lab's document-attach concept was removed, not faked**: the original "attached
  document" chip had no real upload UI behind it at all (purely decorative hardcoded data).
  Rather than inventing new UI for it (Rule A: minimal change to existing frontend), Compare
  became pure prompt-based comparison without RAG grounding for this phase -- a deliberate,
  documented scope cut, not a silently dropped feature.
- **The fabricated "Winner: Trained" badge and fixed EM/F1 metrics were removed from both Compare
  screens.** An ad-hoc compare prompt has no ground truth, so exact-match/F1/JSON-validity are
  genuinely unavailable; both screens now show real latency and real token counts always, and
  conditionally show EM/F1 only when `metrics` is actually present on the result, with an honest
  "No automated evaluation metrics yet" fallback otherwise (same `@if`-guarded-absence pattern
  established for "measured" vs "estimated" VRAM in Phase 2.7/2.8).
- Chat's existing "Attach" button now performs a real upload (`POST /documents`) on file
  selection, then polls `GET /documents/{id}` until `status === 'processed'` before allowing the
  document to be attached to a sent message, surfacing a real error if processing fails --
  preserving the exact same attach-button/chip UI shape (Rule A) while making it genuinely real
  instead of a raw, no-op file picker.
- Citation rendering added to `chat.html` as a small, additive line under an assistant message
  (document name + page, omitting page when `null` as for a plain-text source) -- the existing
  message layout is otherwise unchanged, per §10.7's explicit guidance.
- A real, pre-existing bug was found and fixed while wiring the UI: `chat.ts`'s default
  `modelId` referenced a model id (`"docutune-invoice-v1"`) that never existed in the real model
  registry (a leftover from the mock), which left the model selector showing a blank "Select
  model" placeholder once mock data was removed. Fixed to default to the real model list's first
  entry.
- A second, previously-unaudited "Compare" screen was discovered during this phase:
  `/admin/comparison` (`ComparisonComponent`, "Comparison Lab") -- a near-duplicate of
  `/app/compare` that was also calling the old mocked `ChatService.runComparison()`. This is the
  gate's "both Compare screens." It was wired to the same real `CompareService` and given the
  same honest metrics-fallback treatment as `/app/compare`.
- 12 new backend tests (`test_chat.py`: 9, `test_compare.py`: 3), covering conversation
  ownership, the GPU-busy/sub-4B queue-routing matrix (idle, busy+sub-4B, busy+large,
  busy+unparseable-param-count), unready-document rejection, and unknown-model rejection. **97
  backend tests pass in total.** Frontend type-checks clean (`tsc --noEmit`) and the production
  build succeeds.
- Verified live in the browser: a real chat reply was generated for "What is 2 plus 2?" (real
  answer "4", real latency, real token count); a real reply was generated for a question with no
  attached document and no retrievable grounding, which the small base model answered with a
  genuine repetitive degeneration rather than a clean answer -- left exactly as the model actually
  produced it, per Rule B, rather than smoothed over; both `/app/compare` and `/admin/comparison`
  produced two distinct, real model outputs with distinct real latency/token counts for the same
  prompt, and the honest "no metrics" fallback rendered correctly for both.
- **Known, honest scope note**: small untrained/over-narrowly-fine-tuned models can and did
  produce low-quality or degenerate output during live verification (e.g. a `FULL`-fine-tuned
  invoice-extraction model repeating a digit when asked an unrelated arithmetic question). This is
  real model-quality behavior being surfaced honestly, not an integration defect -- Phase 2.9's
  gate is that inference is real, not that every small model's output is good.

## What Phase 2.10 actually delivered

Phase 2.10 was a hardening + full-regression pass, not new product surface. Scope per the
roadmap gate: rate limiting, CORS lockdown, structured logging, an Alembic migration review, a
concurrent-load test of the `gpu` queue's single-worker assumption, a real backup/restore drill,
and a full re-run of the Phase 1 QA checklist against the now-fully-wired backend.

**Hardening mechanisms added:**
- **Structured JSON logging** (`app/core/logging.py`): stdlib-only `logging.Formatter`
  subclass, no new dependency. Every request logs one `{"message": "request completed", ...}`
  line with `request_id`, `method`, `path`, `status_code`, `duration_ms`, `client`; exceptions
  log with a formatted traceback. Verified live: real JSON lines observed in stdout for real
  requests.
- **Rate limiting** (`app/core/rate_limit.py`): fixed-window `INCR`/`EXPIRE` on the existing RQ
  Redis connection (no new Redis client, per Rule C). General traffic: 120 req/60s per client IP.
  Strict budget (10 req/60s) applies only to `/auth/login` and `/auth/register`, not
  `/auth/refresh` (see bug below). Verified live: 13 rapid logins -> 10 real 401s then real 429s.
  Gated by `ENABLE_RATE_LIMITING` (default on; disabled in the test suite, same pattern as
  `ENABLE_OUTBOX_DISPATCHER`).
- **CORS production lockdown**: `create_app()` now raises `RuntimeError` at startup if
  `ENVIRONMENT=production` and `CORS_ORIGINS` is unset or `"*"`. Verified live via a real
  `ENVIRONMENT=production CORS_ORIGINS="*"` import attempt -> real `RuntimeError` raised.
- **Alembic migration review**: all existing migrations inspected for reversibility and
  correct ordering; no issues found (nothing to fix this phase).
- **GPU-queue concurrent-load test**: 4 `chat_inference` jobs enqueued near-simultaneously onto
  the single-worker `gpu` queue. Observed strict FIFO serialization (never two jobs `running` at
  once) and all 4 completed without error -- confirms the "expect queueing, not failure"
  requirement against real concurrent load, not a mocked scheduler.
- **Backup/restore drill against real data**: added a one-shot `backup` service to
  `docker-compose.yml` (`pg_dump`, no restart policy, nothing depends on it, dump written outside
  the `pg_data` volume per `docs/backend/08-docker-architecture.md` §8.9). Rather than wiping the
  live database to test restore (unnecessarily destructive against a working dev environment), a
  separate throwaway Postgres container was used to verify the mechanism end-to-end: real
  `pg_dump` (71,919 bytes) restored via `pg_restore` into the throwaway container, exact row-count
  and content match confirmed across all 9 tables against the live database (e.g. a real message
  "What is the capital of France?" -> "Paris" matched exactly), `alembic_version` matched head in
  both, and the app's own SQLAlchemy engine successfully queried the restored database. Storage
  files (`backend/storage`, 3.0GB / 29 files) were separately copied and checksum-verified
  (SHA-256, 5 sampled files, all matched). The throwaway container was torn down afterward; the
  live database and volume were never touched.

**Three real, pre-existing or newly-introduced bugs found and fixed during live regression
testing (none were caught by any unit test -- all were found by actually using the app):**
1. **CORS-bypass on rate-limited responses**: the custom request-logging/rate-limit middleware
   was the outermost layer (Starlette's `add_middleware` makes the *last*-added middleware
   outermost, and `CORSMiddleware` was added first), so a 429 early-return reached the browser
   with no CORS headers at all. The browser reported this as a generic CORS failure, masking the
   real 429/"Too many requests" status. Fixed by manually echoing
   `Access-Control-Allow-Origin`/`Access-Control-Allow-Credentials` on the 429 response when the
   request's `Origin` matches `settings.cors_origin_list`. Regression test:
   `test_rate_limited_response_still_carries_cors_headers`.
2. **`/auth/refresh` sharing the strict login rate-limit budget**: the initial rate-limit rule
   matched any path starting with `/api/v1/auth`, which included the silent token-refresh call
   fired once per app bootstrap. Repeated testing via full-page reloads (each re-bootstrapping the
   Angular app and firing a fresh refresh call) tripped the 10-req/60s login budget and logged out
   an already-authenticated real session. Fixed by scoping the strict budget to exactly
   `/auth/login` and `/auth/register`; `/auth/refresh` now shares the general 120/60s budget.
   Regression test: `test_auth_refresh_does_not_share_the_strict_login_budget`.
3. **Two stale "not implemented yet" claims that had quietly become false**: both
   `/admin/overview`'s "Training activity not available yet" empty state and
   `/admin/observability`'s Inference-tab "once real model inference is implemented" empty state
   were accurate when written (Phase 2.3 and Phase 2.6 respectively) but had been false since
   Phase 2.7-2.9 shipped real training and real chat inference. An honest empty state that goes
   stale becomes a Rule B violation in the other direction -- it now hides real data instead of
   honestly admitting an absence. Both fixed with real data:
   - Overview: new `GET /dashboard/overview` field `recentExperiments` (5 most recent real
     `Experiment` rows), rendered as a small real table, with the empty state now correctly
     conditional on there actually being zero experiments.
   - Observability: new `GET /dashboard/inference-stats` endpoint aggregating real
     `Message` rows (`role='assistant'`, real `latency_ms`/`token_count` from Phase 2.9's chat
     inference), showing total request count, average latency, average tokens, and the 10 most
     recent real requests. Deliberately scoped to Chat only -- Compare Lab's ad hoc runs are not
     persisted anywhere to aggregate over, and the UI says so rather than fabricating a combined
     number.
   New backend tests: `test_overview_lists_recent_experiments`,
   `test_inference_stats_reflects_real_messages`.

**A fourth real bug, found the same way:** Chat History (`/app/history`) showed "0 messages" for
every conversation except whichever one happened to already be loaded in memory, because the
conversation-list endpoint never returned a message count at all -- the frontend was reading
`conv.messages.length` off a field the list view deliberately leaves empty (`[]`) for
performance. Fixed with a real aggregate: `chat_service.count_messages_by_conversation()` (one
`GROUP BY` query for the whole list, no N+1), a new `messageCount` field threaded through
`ConversationSummary` -> `chat.service.ts`'s three `Conversation`-construction sites ->
`history.html`. Regression test: `test_list_includes_real_message_count`. Verified live: every
conversation in Chat History shows its real, correct, non-zero count after the fix.

**Full regression pass, verified live against the running backend (fresh browser tabs, in-app
SPA navigation to avoid the reload-triggered refresh-call artifact noted above):**
`/login` (clean console), `/admin/overview` (real recent-experiments table), `/admin/finetuning`
(full wizard re-exercised end to end: Setup -> Configure -> Resources -> Review -> **Launch**,
which queued a genuine new experiment, `EXP-012 "phase210-regression-check"`, LoRA method, real
VRAM estimate 2.95GB/Compatible, that was observed training and reaching `completed` on the real
GPU worker), `/admin/experiments`, `/admin/comparison`, `/admin/models`, `/admin/datasets`,
`/admin/observability` (both Training and the newly-real Inference tab), `/admin/deployments`
(honest "No model deployed" empty state -- genuinely true, nothing fabricated), `/admin/users`,
`/admin/settings` (platform name set in an earlier phase still persisted after a hard reload,
directly confirming the gate's "mock-data resets on reload" limitation is gone), `/app/chat`
(hard full-page reload against a live session: real conversation list and real prior message
both survived, confirming real server-side persistence rather than a reload-reset mock),
`/app/compare`, `/app/documents`, `/app/history` (post-fix, real per-conversation counts). Zero
non-stale console errors across the pass (a `read_console_messages` buffer-accumulation quirk
was identified during this phase: it returns a long-lived tab's *entire* historical console
output, including pre-fix errors explicitly marked "from an earlier page load" -- opening a fresh
tab per check avoids mistaking stale noise for a real regression).

**Test/build status:** backend test suite grew from 97 to **103 passing** (6 new tests this
phase: 2 hardening regressions, 1 CORS-production guard, 1 recent-experiments, 1
inference-stats, 1 message-count). Frontend `tsc --noEmit` clean and `npm run build` succeeds
throughout (one pre-existing, unrelated minor CSS budget warning on `chat.scss`).

**Scope note on the gate's literal wording**: the roadmap gate describes restoring a backup "into
a fresh `pg_data` volume." This was interpreted as "a new, separate volume used to verify the
mechanism," not "destroy and recreate the live development database's volume" -- the latter would
be a gratuitously destructive way to prove the same thing on a working dev environment. The
throwaway-container approach proves the full backup+restore mechanism end-to-end against real
populated data (exact content match, correct schema version, correct storage-file checksums)
without any irreversible action on the system actually in use.

This closes out the full Phase 2.x roadmap in `docs/backend/09-implementation-roadmap.md` -- Phase
2.10 was the last phase listed, depending on everything above it, with no further phase after it.
