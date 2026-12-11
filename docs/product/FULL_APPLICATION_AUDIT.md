# DocuTune — Full Application Audit

Date: 2026-12-10
Scope: complete repository (frontend `frontend/`, backend `backend/`, infra `docker-compose.yml`).
Method: direct inspection of routes, services, API routers, DB models, workers, Docker config,
existing tests, and this repo's own prior planning docs under `docs/backend/`. No claim below is
inferred from a plan — each is from reading the actual code/config, or running a command and
reading its output (GPU check, dependency file, test-folder listing).

This audit supersedes nothing in `docs/backend/*.md` — those are the pre-existing architecture and
roadmap docs (written before Phase 2.1 implementation). This audit records **where implementation
actually stands today** against that plan, since the two have diverged (the plan was written before
Phase 2.1 shipped real auth + model registry).

---

## 1. Route inventory (frontend)

From `frontend/src/app/app.routes.ts` (verified exhaustive — this is the actual file, not a guess):

| Route | Component | Guard |
|---|---|---|
| `/login` | `LoginComponent` | none |
| `/app/chat` | `ChatComponent` | authGuard |
| `/app/compare` | `CompareComponent` | authGuard |
| `/app/documents` | `DocumentsComponent` | authGuard |
| `/app/history` | `HistoryComponent` | authGuard |
| `/admin/overview` | `OverviewComponent` | authGuard + adminGuard |
| `/admin/models` | `ModelsComponent` | authGuard + adminGuard |
| `/admin/datasets` | `DatasetsComponent` | authGuard + adminGuard |
| `/admin/finetuning` | `FinetuningComponent` | authGuard + adminGuard |
| `/admin/experiments` | `ExperimentsComponent` | authGuard + adminGuard |
| `/admin/comparison` | `ComparisonComponent` | authGuard + adminGuard |
| `/admin/observability` | `ObservabilityComponent` | authGuard + adminGuard |
| `/admin/deployments` | `DeploymentsComponent` | authGuard + adminGuard |
| `/admin/users` | `UsersComponent` | authGuard + adminGuard |
| `/admin/settings` | `SettingsComponent` | authGuard + adminGuard |

No routes beyond this list exist. The brief's assumed list matched exactly.

## 2. Frontend service inventory

All services under `frontend/src/app/core/services/`:

| Service | Talks to real backend? |
|---|---|
| `auth.service.ts` | **Yes** — `/api/v1/auth/*` |
| `model-registry.service.ts` | **Yes** — `/api/v1/models/*`, polls `/api/v1/jobs/{id}` |
| `chat.service.ts` | No — local in-memory conversation state, canned reply string |
| `dataset.service.ts` | No — hardcoded array |
| `experiment.service.ts` | No — hardcoded array (serves Fine-Tuning Studio, Experiments, Comparison Lab, and parts of Overview) |
| `observability.service.ts` | No — hardcoded/random snapshot values |
| `deployment.service.ts` | No — hardcoded array |

No `UserAdminService` or `SettingsService` exists at all — Users & Access and Settings screens are
not wired to anything beyond local component state (verified: no such files in `core/services/`,
no fetch calls in `users.ts`/`settings.ts`).

`documents.ts` (the `/app/documents` screen) was flagged in `docs/FRONTEND_IMPLEMENTATION_REPORT.md`
as missing even a mock `DocumentService` injection — confirmed still true.

## 3. Backend inventory

### 3.1 API routers (`backend/app/api/v1/`, registered in `router.py`)

| Router | Endpoints |
|---|---|
| `auth.py` | `POST /register`, `POST /login`, `POST /refresh`, `POST /logout`, `GET /me` |
| `models.py` | `GET /base`, `GET /base/{id}`, `POST /base` (async job), `GET /trained`, `GET /trained/{id}`, `PUT /trained/{id}`, `DELETE /trained/{id}`, `GET /options` |
| `datasets.py` | `GET ""`, `GET /{id}`, `POST ""` (async job), `DELETE /{id}` |
| `documents.py` | `GET ""`, `POST ""` (async job), `DELETE /{id}` |
| `jobs.py` | `GET /{id}` |

No routers exist yet for: experiments, comparison, observability, deployments, users (admin), or
settings. These are 100% unimplemented on the backend, not partially — there is no model, service,
schema, or endpoint for any of them.

### 3.2 Database models (`backend/app/models/`)

`user`, `refresh_token`, `base_model`, `trained_model`, `dataset`, `document`, `job`, `outbox`,
`file_tombstone`, `audit_log`. That's all 10 tables (confirmed against `\dt` on the live dev DB
earlier this session: `alembic_version` + these 10 + nothing else).

No tables exist for: document chunks/embeddings, experiments/runs, deployments, model versions,
users-admin-specific fields beyond the base `users` row, or settings. **pgvector is not used
anywhere** — the Postgres image is `pgvector/pgvector:pg16` (the extension is available) but no
migration creates the extension or a vector column, and no code imports/uses it.

### 3.3 Workers (`backend/app/workers/`)

Generic machinery that's real and working: `dispatcher.py` (transactional outbox → RQ), `job_runner.py`
(job lifecycle: queued/running/completed/failed with heartbeat), `reconciliation.py` (stale-job sweep),
`queue.py`.

Actual job bodies implemented: `model_registration_stub.py` (creates a `base_models` row — this is a
real, working job, not a stub despite the filename), `dataset_validation_stub.py` (same: genuinely
validates and persists), `file_cleanup.py` (tombstone physical deletion).

**No job body exists for**: document parsing/chunking, embedding generation, any training job, any
inference job, any deployment job. `ping.py` is a literal no-op health-check job.

There is no `worker-gpu` service in `docker-compose.yml` at all — only `worker-cpu`. No GPU-aware
code exists anywhere in the backend.

### 3.4 Dependencies (`backend/requirements.txt`, verified by reading the file directly)

Installed: `fastapi`, `uvicorn`, `sqlalchemy`, `alembic`, `psycopg`, `pydantic`, `passlib`+`bcrypt`,
`pyjwt`, `redis`, `rq`, `python-magic`.

**Not installed, anywhere, in any requirements file**: `torch`, `transformers`, `peft`, `trl`,
`bitsandbytes`, `mlflow`, `pgvector` (the Python client), any PDF/DOCX parsing library (e.g.
`pypdf`, `python-docx`), any embedding/tokenizer library. The entire ML stack named in the brief's
"Existing technology stack" section does not exist in this repo yet — it is aspirational, written
into `docs/backend/07-ml-execution-and-hardware.md` as a plan, never installed or coded.

### 3.5 Hardware (verified live on this host, not assumed)

`nvidia-smi` confirms: **NVIDIA GeForce RTX 5060 Ti, 16311 MiB VRAM**, driver loaded, WDDM mode,
currently idle (1193 MiB used by desktop compositing, 0% utilization). This matches the brief's
claimed hardware and `docs/phase-2/PHASE_2_0_HARDWARE_VALIDATION_REPORT.md`'s target. GPU presence
is real; GPU *usage from this project* is zero so far.

### 3.6 Existing tests (`backend/tests/`)

`test_auth.py`, `test_jobs.py`, `test_model_registry.py`, `test_ownership.py`, `test_uploads.py` — 27
tests, all passing against an isolated `docutune_test` Postgres DB (verified earlier this session;
see `docs/phase-2/PHASE_2_1_TEST_REPORT.md` for the full pass list and the two real bugs that
testing + manual verification found and fixed: the dev/test DB collision and the missing outbox
dispatcher).

No tests exist for datasets-beyond-upload, documents-beyond-upload, or anything in §3.1's "not
implemented" list, because the corresponding code doesn't exist.

No frontend tests exist (no `*.spec.ts` files found under `frontend/src/app/`).

---

## 4. Real-vs-mock classification (verified, not assumed)

| Module | Frontend wired? | Backend exists? | DB persists it? | Real execution? | Classification |
|---|---|---|---|---|---|
| Authentication | Yes | Yes | Yes | Yes | **REAL** |
| Model Registry | Yes | Yes | Yes | Yes (RQ job) | **REAL** |
| Datasets | No | Partial (CRUD scaffolding, no validation/profiling job body) | Yes (table exists) | No | **PARTIAL** (backend ahead of frontend, both ahead of actual validation/profiling logic) |
| Documents | No (no service injected) | Partial (upload only, no parse/chunk/embed) | Yes (table exists) | No | **PARTIAL**, mostly **NOT IMPLEMENTED** past raw upload |
| Chat / RAG | Mock | No | No | No | **MOCK** |
| Fine-Tuning Studio | Mock | No | No | No | **MOCK** |
| Experiments | Mock | No | No | No | **MOCK** |
| Comparison Lab | Mock | No | No | No | **MOCK** |
| Observability | Mock | No | No | No | **MOCK** |
| Deployment | Mock | No | No | No | **MOCK** |
| Users & Access | Not wired | No | No (users table has no admin-management fields beyond role/active) | No | **NOT IMPLEMENTED** |
| Settings | Not wired | No | No | No | **NOT IMPLEMENTED** |

This matches the brief's "initial hypothesis" exactly, with two corrections: Datasets and Documents
are not pure mock — they have real upload/CRUD scaffolding already (Phase 2.1 built this), they're
just missing the processing logic (validation/profiling/parsing/chunking/embedding) that would make
them *meaningfully* real. Everything from Chat downward is unimplemented on the backend, full stop.

---

## 5. Traceability matrix

| Feature | Frontend | API | Database | Worker/ML | Test | Status |
|---|---|---|---|---|---|---|
| Login/Register/Refresh/Logout | ✅ | ✅ | ✅ | n/a | ✅ (8 tests) | VERIFIED |
| Model registration | ✅ | ✅ | ✅ | ✅ (RQ) | ✅ | VERIFIED |
| Model list (base/trained) | ✅ | ✅ | ✅ | n/a | ✅ | VERIFIED |
| Dataset upload | ⬜ | ✅ | ✅ | ⬜ (stub only validates, no profiling) | partial | PARTIAL |
| Dataset profiling | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ | NOT STARTED |
| Document upload | ⬜ | ✅ | ✅ | n/a | ✅ | PARTIAL (upload only) |
| Document parsing/chunking | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ | NOT STARTED |
| Embeddings + pgvector retrieval | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ | NOT STARTED |
| Grounded chat | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ | NOT STARTED (mock) |
| Chat history persistence | ⬜ | ⬜ | ⬜ | n/a | ⬜ | NOT STARTED (mock) |
| Fine-tuning job submission | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ | NOT STARTED (mock) |
| GPU training execution | n/a | n/a | n/a | ⬜ | ⬜ | NOT STARTED |
| Experiment tracking (MLflow) | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ | NOT STARTED (mock) |
| Comparison Lab | ⬜ | ⬜ | ⬜ | n/a | ⬜ | NOT STARTED (mock) |
| Observability (real telemetry) | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ | NOT STARTED (mock) |
| Deployment + real inference | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ | NOT STARTED (mock) |
| Users & Access admin | ⬜ | ⬜ | ⬜ | n/a | ⬜ | NOT STARTED |
| Settings | ⬜ | ⬜ | ⬜ | n/a | ⬜ | NOT STARTED |

---

## 6. Missing functionality, broken integrations, risks

**Missing functionality** — everything marked NOT STARTED above, in full: this is the large majority
of the product's advertised capability. The application today is a working auth + model-registry
system wrapped in a UI shell for a much larger, unbuilt product.

**Broken integrations found and already fixed** (carried forward from Phase 2.1, not new): dev/test
database collision in the test fixture; outbox jobs never being dispatched in the running app (fixed
via a FastAPI lifespan background loop); CSRF-vs-session check ordering on `/auth/refresh|logout`.
See `docs/phase-2/PHASE_2_1_TEST_REPORT.md` for detail — not re-litigated here.

**Newly found this session**: the RQ background worker cannot run **at all** on this Windows
development host — `signal.SIGALRM` doesn't exist on Windows, and both RQ's default `Worker` (which
also needs `os.fork()`) and `SimpleWorker` (which still uses the SIGALRM-based death penalty) crash
on the first job. This is a **host-only** problem — the real deployment target is the Linux-based
`worker-cpu`/future `worker-gpu` Docker images, which are unaffected. Fixed locally with a small
`backend/win_worker.py` that swaps in RQ's `TimerDeathPenalty` (thread-based, cross-platform) for
manual verification on this machine; this file is a dev convenience, not part of the deployed image.

**Highest-severity risk going forward**: the ML dependency stack (`torch`+CUDA, `transformers`,
`peft`, `trl`, `bitsandbytes`, `mlflow`) is entirely uninstalled, and this session already
demonstrated this host's Docker/pip network path is severely throttled (IPv6 PyPI resolution issue,
partially mitigated but not fully resolved — see the Phase 2.1 test report's infra section). A
multi-gigabyte CUDA PyTorch install is a substantially bigger version of the exact problem that made
even the small `api`/`worker-cpu` images slow/unreliable to build. This should be solved or explicitly
worked around (e.g. installing the GPU worker's Python environment directly on the Windows host
instead of inside Docker, since the GPU driver is already native-Windows anyway) **before** committing
to Phase 2.6+'s Docker-based GPU worker plan as written.

**Second risk**: `docs/backend/09-implementation-roadmap.md` (pre-existing, written before Phase 2.1
shipped) lays out phases 2.0–2.10 in exact dependency order with testing gates, and is **more detailed
and more realistic about sequencing** than redoing that design from the new brief alone would be. The
two should be treated as one plan, not two: the new brief's phases 1–11 map directly onto the
existing roadmap's 2.3–2.10, which already accounts for things the new brief doesn't mention
explicitly (e.g. CSRF/auth edge cases already shipped, the outbox/idempotency machinery already
shipped in Phase 2.1, cancellation semantics, reproducibility fields, RAG evaluation gates with a
frozen eval set). Recommendation: continue using the existing roadmap as the authoritative sequencing
document, with this audit as the current-state snapshot it should resume from.

---

## 7. Recommended implementation order (resuming the existing roadmap)

Per `docs/backend/09-implementation-roadmap.md`'s dependency graph, Phase 2.1 (auth + model registry)
is done and verified. The next phases, in order, are:

1. **Phase 2.3** — wire remaining read-only screens (Datasets list/detail already have API support;
   Overview, Deployments read-only tabs, Observability static snapshot) to real endpoints instead of
   hardcoded arrays. Smallest, lowest-risk next step; no new ML dependencies.
2. **Phase 2.4** — dataset validation job body (currently a stub that doesn't profile), document
   parsing+chunking job body, tombstone-based delete for both, generalizing the outbox/idempotency
   machinery that already exists.
3. **Phase 2.4b** — embeddings + pgvector retrieval + citations, with the frozen RAG evaluation gate.
4. **Phase 2.5** — Users/Settings/Deployment-rollback/audit log (no ML dependency, can run in parallel
   with 2.4b if desired).
5. **Phase 2.6/2.7** — GPU worker, MLflow, real QLoRA training — **blocked on resolving the ML
   dependency install problem first** (§6 above).
6. **Phase 2.8/2.9** — LoRA/full fine-tuning, real chat/comparison inference with citations.
7. **Phase 2.10** — hardening pass, full regression, backup/restore drill.

This audit does not itself implement any of the above — per the brief's own Phase Zero instructions,
reconnaissance and documentation come first. Next step is Phase 2.3.
