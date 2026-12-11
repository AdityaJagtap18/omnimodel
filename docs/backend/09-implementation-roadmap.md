# 9. Implementation Roadmap (revised)

Each phase has a **testing gate**: implementation does not proceed to the next phase until the gate
passes. This is the same "don't claim untested functionality as complete" discipline the master prompt
applies to Phase 1, carried into Phase 2's internal sequencing. This revision folds in the review's
additional requirements (reliable job execution, expanded auth, RAG, hardware verification staging,
Docker health/backup) at the phase where each one actually belongs, rather than appending them as a
separate tail-end phase.

## Phase 2.0 — Hardware verification, Stages 1–3 (no code beyond a throwaway script, ~1–2 hours)

> **Revision note (post-review, consistency fix):** this phase now references the canonical five-stage
> sequence in [07-ml-execution-and-hardware.md §7.6](07-ml-execution-and-hardware.md) by its exact stage
> numbers, matching that section 1:1 (an earlier draft of this roadmap used a different 4-stage count).

- Run **Stage 1** (host CUDA/PyTorch verification — driver, capability, a basic CUDA tensor op), **Stage
  2** (BitsAndBytes compatibility verification — a synthetic 4-bit-layer smoke test, independent of any
  real model), and **Stage 3** (model loading and forward-pass testing — a real small model, 4-bit load,
  forward pass, short generation, first real VRAM reading), all outside Docker, standalone, in that order.
- Record the exact working driver/CUDA/PyTorch/bitsandbytes versions in that document as a dated
  "verified working set," superseding the target versions there if they differ.
- **Gate**: Stage 1's capability check and basic CUDA op succeed; Stage 2's synthetic 4-bit forward pass
  succeeds with no kernel-image error; Stage 3's real small-model 4-bit load + forward pass + generation
  succeeds and a VRAM figure is recorded. Each stage is reported with its own explicit status
  (PASS/FAIL/BLOCKED/NOT TESTED per
  [docs/phase-2/PHASE_2_0_HARDWARE_VALIDATION_REPORT.md](../phase-2/PHASE_2_0_HARDWARE_VALIDATION_REPORT.md)'s
  vocabulary) — a Stage 2 failure, for instance, blocks Stage 3 but does not itself get reported as a
  Stage 3 failure. If any gate fails, the version pins are revised and re-verified before any other phase
  starts — every later phase assumes Stages 1–3 are already true. (Stage 4 is covered in Phase 2.6, Stage
  5 in Phase 2.7 — both need the Docker image and, for Stage 5, the real training loop to exist first.)

## Phase 2.1 — Core scaffolding, schema foundations, health/backup (depends on: 2.0 for `requirements-gpu.txt` versions only)

- `backend/` skeleton, `app/config.py`, `db/session.py`, Alembic initialized.
- Full schema migrated in this phase, not incrementally per later phase: all tables from
  [03-architecture-and-er-diagram.md](03-architecture-and-er-diagram.md) including `audit_log`,
  `outbox`, `jobs`, `refresh_tokens`, and (pgvector extension + `document_chunks`) from
  [10-document-intelligence-and-rag.md](10-document-intelligence-and-rag.md) — defining the whole schema
  up front avoids a chain of small, order-dependent migrations later and lets every subsequent phase's
  FK/constraint/index assumptions be real from day one.
- Docker Compose brought up with `postgres` (pgvector-enabled image) + `redis` + empty `api`, using the
  health-check-gated `depends_on` and backup approach from
  [08-docker-architecture.md §8.9–8.10](08-docker-architecture.md).
- **Gate**: `docker compose up` brings up all non-GPU services and reports healthy per their
  healthchecks (not just "started"); `GET /api/v1/healthz` returns `200` only once it has itself checked
  DB + Redis connectivity; `alembic upgrade head` runs cleanly against a fresh Postgres including the
  pgvector extension; a manual backup/restore drill (§8.9) succeeds once against this empty schema, to
  prove the mechanics work before there's real data at stake.

## Phase 2.2 — Auth, full scope (depends on: 2.1)

- `users`/`refresh_tokens` tables (already migrated in 2.1) wired up: `/auth/login|refresh|logout|me`,
  JWT issuance/verification, `require_admin`/`get_current_user` dependencies.
- **Full scope per the revised security design**, not just login/logout: credentialed CORS (§6.2),
  double-submit CSRF cookie + interceptor header (§6.3), refresh-token rotation with family-based reuse
  detection (§6.4), session-restoration-on-boot flow (§6.6), account deactivation + role-change
  re-validation on every request (§6.7), admin-forced session revoke (§6.5).
- Frontend: `AuthService` internals swapped to call the real endpoints; `HttpClient` interceptor added
  (bearer header + CSRF header + one-shot silent-refresh-on-401); login screen's existing error-message
  slot surfaces real `401`/`403` messages; app bootstrap gains the one-shot session-restoration check.
- **Gate**: login/logout/refresh/CSRF all work end-to-end against the real DB; `authGuard`/`adminGuard`
  correctly block/allow based on a real token; a tampered/expired token is rejected; a deactivated user's
  existing access token is rejected on its very next request, not just after expiry; a role change takes
  effect on the next request without requiring logout; a page reload restores the session silently when
  a valid refresh cookie exists and bounces to `/login` when it doesn't. **Additionally, per §6.4's
  revised concurrency model**: two genuinely concurrent `POST /auth/refresh` requests presenting the same
  not-yet-rotated token (simulated with two parallel requests fired from a test) both receive the same
  valid new token pair with exactly one rotation having occurred, not an error and not two independent
  rotations; a token replayed *after* its rotation's response-cache window has expired correctly revokes
  the whole family and forces re-login — this is tested as two distinct cases (legitimate race vs. true
  reuse), not just one.

## Phase 2.3 — Read-only data + ownership enforcement (depends on: 2.2)

All GET endpoints that have no async job behind them: `/models/*`, `/datasets` (list/detail, no upload
yet), `/deployments`, `/dashboard/overview`, `/observability/snapshot` (served from static/seeded rows
for now, to unblock the frontend swap before training is wired up), `/conversations` (list/detail of
seeded data).

- Frontend: `ModelRegistryService`, `DeploymentService`, `ObservabilityService` swapped to call these
  endpoints instead of returning hardcoded arrays; `DatasetService.getAll/getById` likewise; every
  swapped service follows the Shape-A signal pattern from
  [02-integration-matrix.md §9](02-integration-matrix.md), with the loading/error states and
  `dt-error-banner` slot from §10 added to each consuming screen.
- Ownership filtering (§3.5/§6.9) enforced and tested specifically here: a second seeded user must not
  be able to fetch another user's conversation by id.
- **Gate**: every admin screen that only reads data (Overview, Model Registry, Deployments, Observability
  read-only tabs, Datasets list/detail) renders real DB-backed data with zero console errors, a visible
  loading state on first load, and a visible, retryable error state when the API is stopped mid-test —
  a direct repeat of the Phase 1 browser QA pass, now against the real backend, plus the new failure-path
  check Phase 1 never needed.

## Phase 2.4 — Reliable background execution + CPU jobs (depends on: 2.3)

- `worker-cpu` container, the **transactional outbox dispatcher** (§5.7), idempotent job bodies with
  RQ-id-based dedup (§5.8), retry-with-backoff for CPU jobs (§5.9), the stale-job reconciliation sweep
  (§5.10), and the **file-tombstone cleanup workflow** (§5.12) — built generically here, since dataset
  validation/document parsing are the first job kinds to exercise outbox/idempotency/retry, and dataset
  deletion is the first to exercise the tombstone cleanup path; every later async or delete-capable
  feature (training, inference, deployment rollback, model-artifact/checkpoint deletion) reuses this
  same machinery rather than each inventing its own.
- Dataset upload + validation job, document upload + parsing job (text extraction + chunking only —
  embedding is Phase 2.4b below), `DELETE /datasets/{id}` and `DELETE /documents/{id}` wired to the
  tombstone workflow (mark-deleted + insert tombstone in one transaction, async file cleanup), generic
  `/jobs/{id}` endpoint.
- Frontend: `DatasetService.upload()` and the new `DocumentService` swapped to the Shape-C async pattern
  (§9 of the integration matrix) with the `pollJob` helper (§10); `DocumentsComponent` gains the
  `DocumentService` injection it currently lacks (§1.6 of the audit).
- **Gate**: uploading a real dataset file transitions `processing → valid` via the actual worker (not a
  `setTimeout`), visible in the UI; a malformed upload is rejected with a clear error shown in the UI;
  **killing the `worker-cpu` container mid-job and restarting it** leaves the job correctly `failed`
  (not stuck `running`) via the reconciliation sweep, and resubmitting the same file does not create a
  duplicate processed row (dedup-by-hash, §5.8); an API-process restart between the DB write and the
  outbox dispatch (simulated by pausing the dispatcher) still results in the job eventually running once
  the dispatcher resumes; **deleting a dataset/document immediately hides it from every read endpoint
  while its physical file is confirmed, by inspecting the filesystem directly in the test, to still exist
  briefly afterward and then be gone once the tombstone job runs** — proving the two steps are actually
  decoupled, not merely documented as decoupled; a tombstone whose deletion is forced to fail (e.g. by
  making the file read-only) retries per §5.9's backoff and surfaces as `status="failed"` in
  `GET /api/v1/admin/tombstones?status=failed` rather than being silently dropped.

## Phase 2.4b — Document intelligence: chunking, embeddings, retrieval, citations (depends on: 2.4)

- `ml/document_parser.py` (parse + chunk, extending 2.4's job), `ml/embeddings.py` (embedding registry,
  §10.4/§10.10), `ml/vector_store.py`'s pgvector implementation (§10.5), retrieval with mandatory
  owner-scoped and embedding-model-scoped filtering (§10.6/§10.10), the frozen RAG evaluation set and
  `run_rag_eval.py` baseline procedure (§10.9).
- Wired into the existing Chat "attach a document" flow and into the inference job stub (full inference
  itself lands in 2.9; this phase proves retrieval + citation data independent of the LLM call by
  stubbing the generation step).
- **Gate**: uploading a document produces real embedded, searchable chunks; a retrieval query for one
  user's document never returns another seeded user's chunks even when queried without a document-id
  filter (the owner-scope test is the one that matters most here); a scanned/no-text-layer PDF is
  flagged `needs_ocr` rather than silently producing empty chunks; deleting a document's rows/chunks is
  immediate while its physical file follows the same tombstone-cleanup path as Phase 2.4 (verified the
  same two-step way: hidden from retrieval immediately, file confirmed removed once the tombstone job
  runs). **Additionally, the RAG evaluation gate from §10.9 must pass**: `run_rag_eval.py` executes
  successfully against the frozen 25–30-pair eval set and produces a committed
  `docs/phase-2/rag_eval_baseline.json` with real (not fabricated) precision/recall/citation-correctness/
  latency numbers — Phase 2.9 is not allowed to build real chat inference on top of retrieval whose
  quality has never actually been measured once.

## Phase 2.5 — Users, Settings, Deployments mutations, audit log (depends on: 2.4's patterns, not its code)

- New `UserAdminService`/`SettingsService` endpoints; `UsersComponent`/`SettingsComponent` gain real
  service injections (the other two gaps from §1.6).
- `POST /deployments/{id}/rollback` implemented against the existing `deployments`/`model_versions`
  tables (no GPU dependency — a pointer swap, §3.2/§3.6).
- `audit_log` writes added to every mutating admin action and auth-sensitive action introduced so far
  (role changes and deactivation already covered in 2.2; this phase adds dataset delete, user
  invite/remove, settings save, deployment rollback).
- **Gate**: inviting/removing a user, saving settings, and rolling back a deployment all persist across
  a page reload; each of those actions produces exactly one correct `audit_log` row with accurate
  before/after metadata where applicable (role changes, deactivation).

## Phase 2.6 — MLflow + GPU worker skeleton, Hardware Stage 4, no real training yet (depends on: 2.0, 2.4)

- `mlflow` service stood up; `worker-gpu` container built; **Hardware Verification Stage 4**
  (§7.6/§8.8's GPU-visibility-inside-Docker checklist) run and passed from inside the built image, not
  just on the host. **This stage proves visibility only** — it is explicitly not reported as "Docker GPU
  compatibility verified" (that claim waits for Stage 5 in Phase 2.7).
- `ml/hardware.py`'s NVML-based resource estimator implemented (using the §7.3 static table, explicitly
  flagged `basis: 'estimated'`, §7.8) and wired to `POST /experiments/estimate`.
- **Gate**: `worker-gpu` container passes the full Stage-4 checklist (host `nvidia-smi` → Docker base
  image `nvidia-smi` → this project's `worker-gpu` `nvidia-smi` → `torch.cuda.is_available()` inside
  `worker-gpu`, all four green); the Fine-Tuning Studio wizard's "Resources" step shows real estimates
  with the new `basis: 'estimated'` caveat note visible, and correctly flags `gpuCompatible: false` for
  an oversized full-fine-tune request on a 7B model.

## Phase 2.7 — Real training: QLoRA first, Hardware Stage 5, reproducibility fields (depends on: 2.6)

- `ml/registry.py`, `ml/qlora_runner.py`, `workers/jobs/training.py` end-to-end for the `qlora`
  adaptation method and `sft` objective only — the combination §7.3 identifies as reliably fitting the
  hardware across the whole model catalog.
- **Hardware Verification Stage 5** (§7.6): model load + the small training smoke test run through this
  real `training.py` path, **inside `worker-gpu`**, peak VRAM is measured and written to
  `ml/measured_vram.json`, and only after it passes is "Docker GPU compatibility" reported as verified
  for the `qlora`/`sft` pairing and does that pairing drop its "provisional estimate" caveat. If Stage 5
  fails, the actual error is recorded and reported — the pairing stays unverified; it is never marked
  passed by falling back to a CPU-only run.
- Full reproducibility persistence from §3.9: `base_model_revision`, pinned `dataset_version_id`,
  complete `hyperparameters`, `seed`, `eval_config`, `mlflow_run_id` all written per experiment.
- Cancellation semantics (§5.11: checkpoint-boundary flag check, final-checkpoint-then-stop) implemented
  here, since this is the first phase with a real, cancellable long-running loop.
- `POST /experiments` fully wired; `ExperimentsComponent`/`OverviewComponent`/`ObservabilityComponent`
  switched from `ExperimentService`'s hardcoded array to the real endpoints, with live polling.
- **Gate**: launching a QLoRA SFT run on the smallest practical dataset (a trimmed sample, not the full
  12k-row `invoice_dataset_v2`, for turnaround time) completes end-to-end: `queued → running →
  completed`, loss points populate the Observability chart in near-real-time, an MLflow run appears with
  matching metrics, a `model_versions` row and artifact are created, and the model shows up in Model
  Registry. **Additionally**: cancelling a run mid-training actually stops it within one checkpoint
  interval and leaves a `cancelled` (not stuck `running`) row; re-reading the completed experiment's
  reproducibility fields and resubmitting them produces a second run with matching eval metrics within
  normal training-run variance. This is the single most important gate in the whole roadmap — it proves
  every layer (API → outbox → Redis/RQ → GPU worker → PEFT/TRL/BitsAndBytes → MLflow → Postgres →
  polling frontend) together, once, including failure and cancellation paths, not just the happy path.

## Phase 2.8 — LoRA and Full fine-tuning (depends on: 2.7)

- `ml/lora_runner.py`, `ml/full_runner.py`, extending the same proven pipeline; each pairing's own
  Stage-4 smoke test (§7.6) run and recorded before it loses its "provisional" caveat.
- **Gate**: a LoRA run and a (small-model) full fine-tune run both complete via the identical pipeline
  Phase 2.7 validated, with correct VRAM-estimate gating (now using measured, not just estimated, figures
  for whichever pairings have passed their own Stage 4) preventing an oversized full-fine-tune attempt.

## Phase 2.9 — Chat / Comparison inference on real models, with citations (depends on: 2.7, 2.4b)

- `workers/jobs/inference.py`: base-model and trained-model (adapter-merged) inference for chat replies
  and the Compare Models / Comparison Lab flow, now also consuming 2.4b's retrieval pipeline to produce
  the `citations` field on `ChatMessage` when a document is attached.
- CPU-fallback path for sub-4B models (§7.4) implemented and tested specifically under "GPU busy
  training" conditions.
- **Gate**: Chat and both Compare screens produce real model output (not the mock's fixed JSON string)
  with latency/token counts reflecting actual inference; a chat reply to a message with an attached
  document includes accurate citations (page number + snippet resolve to real content in the source
  file); the existing display-name resolution fix from Phase 1 (showing "Qwen2.5-7B (Untrained)" rather
  than the raw id) continues to work unchanged since it operates on `ModelRegistryService` data the
  backend now supplies; a chat request submitted while a training job holds the GPU either correctly
  queues (large model) or correctly falls back to CPU (sub-4B model) rather than erroring.

## Phase 2.10 — Hardening pass (depends on: everything above)

- Rate limiting, CORS lockdown for the real deployment origin, structured logging, Alembic migration
  review, load-test the `gpu` queue's single-worker assumption under concurrent requests (expect
  queueing, not failure), a full backup/restore drill against real (not empty) data, and a full
  regression pass of every Phase 1 screen against the now-fully-wired backend.
- **Gate**: the full Phase 1 screen-by-screen QA checklist (from
  `docs/FRONTEND_IMPLEMENTATION_REPORT.md`) re-run against the live backend, zero console errors, with
  the one intentional behavior change noted explicitly: the "mock-data resets on full page reload"
  limitation is gone everywhere, superseded by real persistence; a full backup-then-restore cycle against
  a populated database and artifact volume succeeds and the restored instance passes the same QA
  checklist.

## Dependency summary

```
2.0 (hw stages 1-2-3: host CUDA/PyTorch → bitsandbytes → small-model load+forward)
 ├──► 2.1 (scaffolding, full schema, health/backup) ──► 2.2 (auth, full scope) ──► 2.3 (reads + ownership)
 │                                                                                        │
 │                                                                                        ▼
 │                                                                       2.4 (reliable CPU jobs: outbox,
 │                                                                            idempotency, retry, stale-recovery)
 │                                                                                 │           │
 │                                                                                 ▼           ▼
 │                                                                     2.4b (RAG: chunk/     2.5 (users/
 │                                                                      embed/retrieve/cite)   settings/
 │                                                                                 │            rollback/audit)
 └──► 2.6 (GPU worker skeleton, hw stage 4: Docker GPU visibility only) ◄───────┘
          │
          ▼
        2.7 (QLoRA e2e, hw stage 5: model load+train inside worker-gpu, reproducibility,
             cancellation — this is where "Docker GPU compatibility: verified" is first earned)
          │                              │
          │                              └──────────► 2.9 (inference + citations, needs 2.4b) ──► 2.10 (hardening)
          └─────────────────────────────────────────────────────────────────────────────────────────┘
                                         2.8 (LoRA/Full) ◄── 2.7
```

Nothing in Phase 2 begins until this revised architecture set is explicitly approved, per the stop
condition in the original request and its follow-up review.
