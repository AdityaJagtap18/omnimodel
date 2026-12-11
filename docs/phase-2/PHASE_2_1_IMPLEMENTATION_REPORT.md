# Phase 2.1 — Implementation Report

Scope, rationale, and the full endpoint/DB/security design are in
`docs/phase-2/PHASE_2_1_IMPLEMENTATION_PLAN.md`, `PHASE_2_1_API_CONTRACTS.md`, and
`PHASE_2_1_DATABASE_SCHEMA.md`. This report covers what was actually built, what was actually
run, and what is left.

## What was implemented

**Backend** (`backend/app/`): a modular FastAPI application —
- `core`/`config.py`/`deps.py`: settings, JWT/password hashing, storage path safety, auth dependencies.
- `db/`, `models/`: SQLAlchemy 2.x models for `users`, `refresh_tokens`, `base_models`,
  `trained_models`, `datasets`, `documents`, `jobs`, `outbox`, `file_tombstones`, `audit_log`.
- `schemas/`: Pydantic `CamelModel`-based request/response shapes matching the existing Angular
  TypeScript interfaces field-for-field.
- `services/`: `auth_service.py` (registration, login, refresh-token rotation with reuse
  detection and a concurrency cache — `docs/backend/06-security-design.md §6.4`),
  `model_service.py`, `dataset_service.py`, `document_service.py`, `job_service.py`,
  `outbox_service.py`, `tombstone_service.py`.
- `workers/`: `queue.py` (Redis/RQ connection), `dispatcher.py` (outbox → RQ), `reconciliation.py`
  (stale-job recovery), `jobs/ping.py` (the demonstrative CPU job), `jobs/dataset_validation_stub.py`,
  `jobs/model_registration_stub.py`, `jobs/file_cleanup.py` (tombstone sweep).
- `api/v1/`: `auth.py`, `models.py`, `datasets.py`, `documents.py`, `jobs.py`.
- `main.py`: app factory, CORS, uniform `{detail, code}` error envelope, `/health`, and — added
  during verification (see "Bugs found" in the test report) — a background asyncio loop that
  drains the outbox table into RQ every second, since nothing else in the running process did.
- `alembic/`: one migration (`1b315af1e110_initial_schema`), generated via `--autogenerate`
  against a live Postgres rather than hand-written, applied successfully to a clean database.
- `tests/`: 27 tests across 5 files, running against a real, isolated Postgres database
  (`docutune_test`), not SQLite.
- `Dockerfile.api`, `Dockerfile.worker-cpu`, `docker-compose.yml`, `.env.example`.

**Frontend** (`frontend/src/app/`), integration only — no redesign, no new screens:
- `environments/environment.ts` / `environment.development.ts` + an `angular.json`
  `fileReplacements` entry, for environment-based API URL config.
- `core/services/auth.interceptor.ts` (new): attaches `Authorization: Bearer`, retries once on a
  single 401 via a silent refresh.
- `core/services/auth.service.ts` (rewritten internals, same public signal-based API — `login()`,
  `logout()`, `isAuthenticated`, `role`, `currentUser$`): now calls the real
  `/api/v1/auth/*` endpoints; adds `silentRefresh()` and `initializeSession()` (used once by an
  app initializer so a returning user's session is restored before the router activates any
  guarded route) and `accessToken()`/`apiUrl` (used by the interceptor).
- `core/services/model-registry.service.ts` (rewritten internals, same public API — `getBaseModels()`,
  `getTrainedModels()`, `getBaseModelById()`, `getChatModelOptions()`, `getDeployedCount()`, plus the
  pre-existing `baseModels$`/`trainedModels$` signals): now backed by `GET /models/base` and
  `GET /models/trained`, with a small adapter mapping the backend's shape onto the frontend's
  existing `BaseModelInfo`/`TrainedModelInfo` interfaces (see "Known limitations" below for the two
  fields that don't have a real backend source yet). Adds `registerBaseModel()` for the one
  create-flow wired up (see below).
- `app.config.ts`: wires the interceptor and the app initializer.
- `features/auth/login/login.ts`: `submit()` now calls the real async `login()` observable
  instead of a `setTimeout` mock delay.
- `features/admin/models/models.ts` + `.html` + `.scss`: the "Register Base Model" modal, which
  in the mock only closed itself with no request sent, now actually calls `POST /models/base`,
  polls the returned job, shows a loading/error state, and refreshes the list on completion. The
  table bindings were switched from one-time snapshot reads to live signal reads
  (`baseModels()`/`trainedModels()`) so a newly-registered model appears without a page reload.

No other screen (datasets, documents, chat, experiments, comparison, fine-tuning studio, users,
settings, overview's dashboard tiles) was touched — they still read mock data, exactly as scoped.

## API endpoints implemented

19 endpoints across auth, models, datasets, documents, and jobs. Full per-endpoint detail
(method, auth, role, request/response schema, error codes, ownership rules):
`docs/phase-2/PHASE_2_1_API_CONTRACTS.md`.

## Database tables and relationships

10 tables (`users`, `refresh_tokens`, `base_models`, `trained_models`, `datasets`, `documents`,
`jobs`, `outbox`, `file_tombstones`, `audit_log`) plus Alembic's own `alembic_version`. Full
column list, FKs, and what's deliberately not yet created: `docs/phase-2/PHASE_2_1_DATABASE_SCHEMA.md`.

## Auth / security design

- Passwords: bcrypt via passlib (`bcrypt==4.0.1` pinned — see test report for why).
- Access tokens: JWT, HS256, 15-minute expiry, `sub`/`role` claims.
- `role`/`status` are **re-read from the database on every request** (`get_current_user`), not
  trusted from the JWT claim — so a demoted or deactivated user loses access immediately, not
  after the token's natural expiry.
- Refresh tokens: opaque random tokens, only their SHA-256 hash is stored; row-locked
  (`SELECT ... FOR UPDATE`) rotation with a short-lived cached response so two genuinely
  concurrent refreshes (e.g. two tabs) both succeed with the identical new pair, while a replay
  outside that window revokes the entire token family.
  `docs/backend/06-security-design.md §6.4`; tested in `test_auth.py`.
  **Correction made during verification**: the refresh/logout CSRF check originally ran before
  checking whether a session cookie was even present, producing a confusing `403` for an already
  logged-out client; reordered to return `401` in that case.
- CSRF: double-submit cookie (`csrf_token`, non-httpOnly) + `X-CSRF-Token` header, required on the
  two cookie-driven endpoints (`/auth/refresh`, `/auth/logout`).
- Ownership: enforced in the service layer, not just the route layer; cross-user document access
  returns `404` (not `403`), so a guess at another user's id can't even confirm the id exists.
- Uploads: extension allowlist, size cap, SHA-256 checksum for duplicate detection, server-generated
  filenames (the original filename is validated for path-traversal/separator characters and never
  used as a storage path), physical files kept outside any served path.
- Deletion: recoverable, not transactional-impossible — a `file_tombstones` row is written in the
  same transaction as the soft-delete; the physical file is removed later by an async sweep job,
  never inside the request's own transaction.

## Docker services

`postgres` (`pgvector/pgvector:pg16`, host port 5439), `redis` (`redis:7`, host port 6389), `api`
(host port 8010), `worker-cpu`. `worker-gpu`, `mlflow`, and a frontend service are intentionally
not included — out of scope per the brief ("keep the GPU worker separate... can be implemented in
a later phase"). Host ports were remapped off the defaults (5432/6379/8000 → 5439/6389/8010)
because this machine already runs several unrelated Docker Compose projects bound to those ports;
internal container-to-container ports are unchanged.

## Angular integration changes

Covered under "What was implemented" above. Net effect: the existing UI is pixel-identical to
before (verified via screenshots) and now authenticates and lists the model registry against the
real backend, including a real create-model flow driven by the real job pipeline.

## Test results

See `docs/phase-2/PHASE_2_1_TEST_REPORT.md` for the full, itemized PASS/FAIL/BLOCKED breakdown and
every bug actually found while running these checks. Summary: 27/27 backend tests pass against
real Postgres; Angular production build passes; live manual verification of login, session
restore, model-registry listing, and a full real outbox→RQ→worker→DB model-registration all pass.

## Known limitations

- **Quantization and model-version history are not yet tracked by the backend.** The frontend's
  `BaseModelInfo.quantization` and `TrainedModelInfo.versionHistory` fields have no real backend
  source in Phase 2.1 (no `model_versions` table yet); the adapter in `model-registry.service.ts`
  fills `quantization: 'N/A'` and synthesizes a single-entry version history from the one real
  version that exists, rather than fabricating prior versions. This should be revisited once a
  `model_versions` table exists (Phase 2.2+).
- **The model-registration job body is a stub.** It writes the `base_models` row and marks itself
  complete immediately; it does not actually probe Hugging Face Hub for real metadata. The
  `202 + poll` contract is real and will not need to change when a real worker body replaces the
  stub — this was a deliberate Phase 2.1 scoping decision, not an oversight (see the
  implementation plan §2).
- **Dataset validation is a stub** (does the file parse at all — JSONL/CSV/JSON — not full
  schema/quality-score validation).
- **RAG is not implemented.** Documents can be uploaded and listed; nothing parses, chunks, or
  embeds them yet.
- **Windows-host RQ worker verification used a workaround** (`SimpleWorker` instead of the default
  forking `Worker`, since `os.fork`/`SIGALRM` don't exist on Windows) — irrelevant to the actual
  Linux-based `worker-cpu` Docker image, which uses the standard `Worker` class without issue.
- **Docker image build for `api`/`worker-cpu`** was slow on this development host due to a
  throttled outbound network path from Docker's network to PyPI (confirmed independent of this
  project's own configuration via a bare `python:3.12-slim` container). Mitigated with an
  IPv4-preference `/etc/gai.conf` tweak and splitting the `pip install` into smaller,
  independently-cached layers. Final build status at hand-over time: see the test report's
  Infrastructure section.

## Outstanding risks for Phase 2.2

- The outbox dispatcher and stale-job reconciliation currently run as a background task inside
  the `api` process. This is fine at Phase 2.1's job volume, but if Phase 2.2 introduces real
  GPU-bound fine-tuning jobs with much longer runtimes, reconsider whether the dispatcher should
  become a small standalone service so an `api` restart/deploy never has a window where nothing
  is draining the outbox.
- `model_versions`/`dataset_versions` tables don't exist yet; the adapter-level workarounds noted
  above should be replaced once they do, not left in place indefinitely.
- No rate limiting on `/auth/login` or `/auth/register` yet — worth adding before any
  internet-facing deployment.

## Exact commands to run the application

```powershell
# 1. Start Postgres + Redis (and, once built, api + worker-cpu)
docker compose up -d

# 2. Apply database migrations (the api container's CMD already does this on boot;
#    run manually only if working against the backend directly, outside Docker)
cd backend
.venv\Scripts\python.exe -m alembic upgrade head

# 3. Run the backend test suite
.venv\Scripts\python.exe -m pytest tests/ -v

# 4. Run the backend directly (outside Docker, for local development)
.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8010

# 5. Run the Angular frontend
cd ../frontend
npm install
npm start   # serves on http://localhost:4200 by default, pointed at http://localhost:8010/api/v1
```

Backend API: `http://localhost:8010/api/v1` (or via Docker Compose's `api` service once built).
Health check: `GET /health`.
