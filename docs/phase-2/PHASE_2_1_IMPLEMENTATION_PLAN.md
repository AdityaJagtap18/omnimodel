# Phase 2.1 — Implementation Plan

This plan scopes Phase 2.1 against the **already-approved** backend architecture in `docs/backend/01-11`
(Revision 3) and the real, audited Angular frontend. It does not re-derive that architecture — it cites
it — and narrows it to the foundation-only scope Phase 2.1's brief defines (no full fine-tuning engine, no
production RAG pipeline).

## 1. Existing frontend architecture summary

Confirmed directly against `frontend/src/app` (Angular 22, standalone components, signals, `inject()`
field-level DI, `HttpClient` already provided in `app.config.ts`). Full detail: `docs/backend/01-repository-audit.md`.

- 7 existing signal-based services in `core/services/`, all `providedIn: 'root'`, all read mock in-memory
  arrays today: `ModelRegistryService`, `DatasetService`, `ExperimentService`, `ChatService`,
  `ObservabilityService`, `DeploymentService`, `AuthService`.
- 3 screens (`DocumentsComponent`, `UsersComponent`, `SettingsComponent`) have **no** service boundary yet
  — local signals only. New services (`DocumentService`, `UserAdminService`, `SettingsService`) are
  additive, not a change to an existing interface.
- `AuthService` currently infers role from the logged-in email string and stores a plain object in
  `sessionStorage` — this is the one piece of client-side-trusted logic Phase 2.1 must remove entirely by
  making the backend the sole authority for identity/role (`docs/backend/06-security-design.md §6.1`).
- Two route guards (`authGuard`, `adminGuard`) read `AuthService`'s computed signals; their **signatures
  don't change** — only what feeds them does (a real decoded/verified JWT instead of a trusted blob).
- 7 model/interface files in `core/models/*.ts`; per `docs/backend/02-integration-matrix.md §0`, **ten of
  twelve resources need zero interface changes** — the backend's Pydantic schemas are shaped to produce
  exactly what the frontend already expects (camelCase via `CamelModel`, human-readable `display_id`s
  standing in for UUID primary keys).

## 2. Mock service → future API endpoint mapping

Already fully specified, endpoint-by-endpoint, request/response shape, auth and ownership rules, in
`docs/backend/02-integration-matrix.md` (§1–§8) and `docs/backend/04-api-specification.md`. This plan does
not repeat that table. **Phase 2.1 implements only the following slice of it** (the rest is explicitly
deferred — see §9):

| Area | Phase 2.1 scope |
|---|---|
| Auth (`AuthService`) | Full implementation: register, login, refresh (lock+cache+reuse detection), logout, `/auth/me`, RBAC. |
| Model registry (`ModelRegistryService`) | `GET /models/base`, `GET /models/base/{id}`, `GET /models/trained`, `GET /models/options`, admin `POST/PUT/DELETE` on base/trained models. Model *creation* is synchronous metadata-only in 2.1 (no real HF probing job) — the async job envelope exists (`202` + `JobRef`) but the job body is a stub that marks itself `completed` immediately after writing the row, so the real HF-probe worker can replace the stub body in Phase 2.2 without changing the API contract. |
| Dataset (`DatasetService`) | `POST /datasets` (upload + metadata + checksum + size/type validation), `GET /datasets`, `GET /datasets/{id}`, `DELETE /datasets/{id}` (tombstone pattern). Validation *job* is a foundation stub (marks `validationStatus: "valid"` after a trivial JSONL-parses-at-all check) — full schema/quality-score validation is Phase 2.2. |
| Document (`DocumentService`, new) | Same shape as datasets: upload, list, get, delete (tombstone). No parsing/chunking/embedding — that is RAG, explicitly out of scope per the brief. |
| Jobs / Redis / RQ | Generic `jobs` table, `GET /jobs/{id}`, outbox dispatcher, one demonstrative CPU-only job (`workers/jobs/ping.py`) proving the whole pipeline (enqueue → outbox → RQ → status transition → poll) end to end. |
| Everything else in the integration matrix (experiments, chat, comparisons, observability, deployments, users-admin list, settings) | **Not implemented in 2.1.** Deferred to 2.2+, per the brief's explicit boundary against a full fine-tuning engine/RAG pipeline. |

## 3. Backend module breakdown

Follows `docs/backend/03-architecture-and-er-diagram.md §3.1` exactly, narrowed to what 2.1 needs:

```
backend/
  app/
    main.py, config.py, deps.py
    api/v1/router.py, auth.py, models.py, datasets.py, documents.py, jobs.py
    models/        user.py, refresh_token.py, base_model.py, trained_model.py,
                   dataset.py, document.py, job.py, outbox.py, file_tombstone.py, audit_log.py
    schemas/       common.py, user.py, model.py, dataset.py, document.py, job.py
    services/      auth_service.py, model_service.py, dataset_service.py,
                   document_service.py, job_service.py
    repositories/  (thin query helpers, folded into services/ for 2.1's scope — see §8 risk note)
    workers/       queue.py, dispatcher.py, jobs/ping.py, jobs/dataset_validation_stub.py,
                   jobs/model_registration_stub.py, jobs/file_cleanup.py, reconciliation.py
    core/          security.py, storage.py
    db/            base.py, session.py
  alembic/         env.py, versions/0001_initial.py
  tests/           unit/, integration/, conftest.py
  Dockerfile.api, Dockerfile.worker-cpu
  requirements.txt, .env.example
```

GPU deps (`torch`, `bitsandbytes`, etc.) are **not** in `requirements.txt` at all in 2.1 — there is no
`worker-gpu` yet (explicitly deferred per the brief). `requirements-gpu.txt` and `Dockerfile.worker-gpu`
are created in Phase 2.2 using the Phase 2.0-validated `torch==2.11.0+cu128` pin.

## 4. Database entities and relationships

Full ER diagram: `docs/backend/03-architecture-and-er-diagram.md §3.2`. Phase 2.1 creates the following
tables in its first Alembic migration (a strict subset — `experiments`, `conversations`, `messages`,
`deployments`, `model_versions`, `dataset_versions`, `loss_points`, `platform_settings` are **not**
created in 2.1; they belong to the deferred areas in §2 and are added in later migrations when those
features are built, not speculatively now):

`users`, `refresh_tokens`, `base_models`, `trained_models`, `datasets`, `documents`, `jobs`, `outbox`,
`file_tombstones`, `audit_log`.

`trained_models` keeps `adaptation_method` and `objective` as separate columns (never merged), per
`docs/backend/01-repository-audit.md §1.3`'s explicit instruction to preserve that distinction. See
`docs/phase-2/PHASE_2_1_DATABASE_SCHEMA.md` for full column-level detail.

## 5. API endpoint plan

See `docs/phase-2/PHASE_2_1_API_CONTRACTS.md` for the full method/path/auth/request/response/error table.
Summary of what's implemented: `/auth/*` (5 endpoints), `/models/base*`, `/models/trained*`,
`/models/options` (6 endpoints), `/datasets*` (4 endpoints), `/documents*` (3 endpoints), `/jobs/{id}`
(1 endpoint). 19 endpoints total.

## 6. Security considerations

Implements `docs/backend/06-security-design.md` in full for the auth surface: bcrypt password hashing,
short-lived JWT access tokens, httpOnly refresh cookie with the lock+cache rotation design (§6.4,
row-lock via `SELECT ... FOR UPDATE`, idempotent rotation-response cache, family-wide revoke on unambiguous
reuse), CSRF double-submit cookie on `/auth/refresh`/`/auth/logout`, `require_admin`/`get_current_user`
dependencies re-validating role/status from the DB on every request (not trusting the JWT's `role` claim
in isolation), ownership enforcement in the service layer for `documents` (owner-only) and admin-only gating
for `datasets`/model registry.

## 7. Implementation milestones

Matches the brief's required order exactly: audit → backend foundation → auth → model registry → dataset/
document foundations → Redis/RQ → Docker Compose → Angular integration → verification. Tracked in this
session's task list; each milestone ends with tests run and a short changelog before moving on.

## 8. Testing strategy

- **Unit**: password hashing round-trip, JWT encode/decode, CamelModel aliasing, storage-path safety
  (path-traversal rejection), checksum computation.
- **Integration (real Postgres via Docker Compose, not SQLite)**: full auth flow (register → login →
  refresh → logout), refresh rotation and reuse detection (the two-concurrent-request race and the
  stale-token-replay case), RBAC (admin-only endpoint rejects a `user` token), ownership isolation (user A
  cannot read/delete user B's document), dataset/document upload validation (oversized file rejected,
  wrong extension rejected, path traversal in filename rejected), job lifecycle (enqueue → outbox dispatch
  → RQ pickup → `completed`), Alembic migration from a clean database.
- **Frontend**: `ng build` still succeeds; login flow integration; model registry screen renders real data;
  no visual regression (manual check — no snapshot-testing infra exists yet, not introduced in 2.1 since
  the brief scopes testing infra to backend/infra primarily).

Every test result is recorded with an explicit PASS/FAIL/BLOCKED/NOT TESTED status in
`docs/phase-2/PHASE_2_1_TEST_REPORT.md` — none asserted without actually running it.

## 9. Risks and dependencies

- **Repository/service-layer split**: the full architecture doc specifies separate `repositories/` and
  `services/` layers. For 2.1's narrower scope (5 services, no complex query reuse yet), a full repository
  layer would be premature abstraction for code that has exactly one caller each. **Decision**: fold simple
  queries into the service layer now; introduce `repositories/` when a second service needs to share a
  query (flagged here per §16's instruction to document ambiguities and choose the safest consistent
  option — this is the lowest-risk reading of "avoid giant route files," not a departure from the module
  breakdown's intent).
- **PostgreSQL + pgvector availability**: Phase 2.1 doesn't use `pgvector` yet (no embeddings stored), but
  the Docker Compose Postgres image is `pgvector/pgvector:pg16` from the start, so enabling the extension
  in Phase 2.2 is a migration, not an infrastructure change.
- **Docker Desktop stability on the dev machine**: the Phase 2.0 report recorded one transient Docker
  Desktop backend crash (stale socket file) that self-resolved. If Compose startup hits the same issue
  during 2.1 verification, it will be reported as BLOCKED with the exact error, not silently retried
  forever or assumed fixed.
- **`worker-gpu` does not exist yet** — by design (§3, §11 of the brief). Any test requiring GPU-in-worker
  is `NOT TESTED` in this phase, not `FAIL`.
- **Angular 22 signal/zoneless specifics**: confirmed via the fork audit (frontend uses standalone
  components + signals, `@if`/`@for` control flow, `inject()` at field level) — the HTTP integration
  pattern in `docs/backend/02-integration-matrix.md §9-10` (Shapes A/B/C, shared `job-poller.ts`) is
  followed as specified, no deviation needed.
