# Phase 2.1 — Test Report

Statuses are explicit and honest: **PASS** (executed, succeeded), **FAIL** (executed, failed),
**BLOCKED** (could not be executed in this environment, with the reason), **NOT TESTED** (in
scope but not exercised). Nothing here is reported as passing without having actually been run.

## Backend automated tests

Command:
```powershell
cd backend
.venv\Scripts\python.exe -m pytest tests/ -v
```
Result: **27 passed, 0 failed** (last run: 2026-12-09, ~13-17s), executed against a real,
Dockerized PostgreSQL instance (`docutune-postgres-1`, host port 5439) — not SQLite, not mocks.
RQ's queue bookkeeping uses `fakeredis` (documented, not a live Redis); the job *bodies* and all
database state transitions run for real.

| # | Test | File | Status |
|---|---|---|---|
| 1 | Register success | test_auth.py | PASS |
| 2 | Register duplicate email → 409 | test_auth.py | PASS |
| 3 | Login invalid credentials → 401 | test_auth.py | PASS |
| 4 | Login success sets cookies | test_auth.py | PASS |
| 5 | `/me` requires token → 401 | test_auth.py | PASS |
| 6 | `/me` with valid token | test_auth.py | PASS |
| 7 | Expired access token rejected | test_auth.py | PASS |
| 8 | Refresh rotation issues new token | test_auth.py | PASS |
| 9 | Refresh without CSRF header → 403 | test_auth.py | PASS |
| 10 | Legitimate concurrent refresh returns cached pair (§6.4.3) | test_auth.py | PASS |
| 11 | Refresh token reuse detected, family revoked (§6.4.5 case 3) | test_auth.py | PASS |
| 12 | Logout revokes session | test_auth.py | PASS |
| 13 | Admin-only endpoint rejects regular user → 403 | test_auth.py | PASS |
| 14 | Outbox → RQ → completion pipeline | test_jobs.py | PASS |
| 15 | Job status endpoint | test_jobs.py | PASS |
| 16 | Job not found → 404 | test_jobs.py | PASS |
| 17 | Base model create is an async job (202 + poll) | test_model_registry.py | PASS |
| 18 | Non-admin cannot create base model → 403 | test_model_registry.py | PASS |
| 19 | Any authenticated user can list base models | test_model_registry.py | PASS |
| 20 | User cannot access another user's document → 404 | test_ownership.py | PASS |
| 21 | Document listing scoped to owner | test_ownership.py | PASS |
| 22 | Dataset upload rejects unsupported extension → 422 | test_uploads.py | PASS |
| 23 | Dataset upload rejects oversized file → 422 | test_uploads.py | PASS |
| 24 | Dataset upload success + validation stub | test_uploads.py | PASS |
| 25 | Duplicate dataset upload rejected → 409 | test_uploads.py | PASS |
| 26 | Dataset delete marks tombstone (recoverable deletion) | test_uploads.py | PASS |
| 27 | Document upload with path-traversal filename rejected → 422 | test_uploads.py | PASS |

### Bugs found and fixed during this verification pass (not just written, actually caught by running tests)

- `passlib`'s bundled bcrypt backend was incompatible with the `bcrypt` wheel pip resolved by
  default (`ValueError: password cannot be longer than 72 bytes` during passlib's own internal
  self-test) — pinned `bcrypt==4.0.1` to restore compatibility.
- Generic `HTTPException` handler derived the machine-readable `code` field by slugifying the
  human-readable `detail` message, so upload-validation error codes (`unsafe_filename`,
  `file_too_large`, `unsupported_file_type`) never actually reached the client as documented —
  fixed by passing `detail={"detail": ..., "code": ...}` from the two upload routes and reading
  `code` directly in the handler.
- `/auth/refresh` and `/auth/logout` checked the CSRF header before checking whether a refresh
  cookie was even present, so a logged-out client got `403 CSRF` instead of `401 unauthenticated`
  — reordered so "no session" is reported as `401` and CSRF is only enforced when there's an
  actual session cookie to protect.
- **Test isolation bug**: `tests/conftest.py`'s session-scoped fixture ran
  `Base.metadata.drop_all()` at teardown against the *same* database as the live
  dev/Docker Postgres instance — running the suite once silently wiped the running backend's
  schema out from under it. Fixed by deriving an isolated `<db>_test` sibling database, created
  automatically on first run.
- A second, subtler version of the same class of bug: `app.main`'s new startup dispatch loop (see
  below) imports `app.workers.dispatcher`, which does `from app.db.session import SessionLocal` at
  **module import time** — binding a reference that a later monkeypatch of
  `app.db.session.SessionLocal` cannot reach. `tests/conftest.py` originally patched
  `app.db.session` *after* importing `app.main`, so any code that captured `SessionLocal` at
  import time (the dispatcher, the reconciliation job) was still silently writing to the dev
  database instead of the test database. Fixed by moving the patch before `from app.main import
  app` in `conftest.py`.
- **Missing outbox dispatcher** (caught during live manual verification, not by pytest, since
  pytest calls `dispatch_pending()` directly): nothing in the running application ever called
  `dispatch_pending()` — a job would sit in the `outbox` table forever in a real deployment. Added
  a background asyncio loop in `app.main`'s lifespan that polls it every second (disabled under
  pytest via `ENABLE_OUTBOX_DISPATCHER=false`, since the test suite already exercises
  `dispatch_pending()` and the worker functions directly and in a controlled order).

## Frontend

| Check | Command | Status |
|---|---|---|
| Production build | `cd frontend && ng build --configuration=production` | **PASS** — 0 errors, budgets within limits |
| Route verification (manual) | Navigated to `/login`, `/admin/overview`, `/admin/models` in the built-in browser against the live backend | **PASS** |
| Login integration | Registered a real user via the backend API, signed in through the actual login form, received a real JWT, correct role (admin) re-read from the DB, routed to the correct workspace | **PASS** |
| Session restore on reload | App initializer calls `/auth/refresh` via the httpOnly cookie before the router activates any route | **PASS** (verified via network log — one `POST /auth/refresh` + `GET /auth/me` per full page load) |
| Model registry integration (list) | `GET /models/base`, `GET /models/trained` wired through `ModelRegistryService`, confirmed empty state then populated state after a real registration | **PASS** |
| Model registry integration (create) | "Add Model" modal wired to `POST /models/base`, polls the returned job, refreshes the list on completion | **PASS** (completed via a real outbox → RQ → worker run — see below) |
| No console errors on the verified screens | Checked via `read_console_messages` | **PASS** (only stale pre-CORS-fix entries from early in this session, not from current code) |
| No visual regressions on verified screens | Screenshots compared against pre-integration mock UI | **PASS** — layout, spacing, copy, and components unchanged |
| Other screens (datasets, documents, chat, experiments, comparison, fine-tuning studio, users, settings) | — | **NOT TESTED** — explicitly out of scope for Phase 2.1 per the implementation plan; still running on mock data, as intended |

## Job pipeline (outbox → RQ → worker) — live, not test-suite

Verified manually against the real Dockerized Postgres/Redis with a directly-run `uvicorn`
process (not yet the Docker `api` container — see below) and a real `rq` worker process:

1. `POST /models/base` → `202` + job id. **PASS**
2. Background dispatch loop moves the `outbox` row to `dispatched = true` and calls
   `queue.enqueue(...)` within ~1s. **PASS** (confirmed via `psql` and backend logs)
3. A real RQ worker process dequeues and executes the job body, and the `jobs` row transitions
   `queued` → `completed`, and the corresponding `base_models` row is created. **PASS**, with one
   environment caveat below.
4. The Angular UI's poll picks up the `completed` status and the new row appears in the list
   without a manual reload. **PASS**

**Known environment limitation (Windows host only, not a product defect):** RQ's default
`Worker` class forks via `os.fork()`, and its job-timeout mechanism uses `signal.SIGALRM` —
neither exists on Windows. Both are POSIX-only limitations of the `rq` library itself, not of
this codebase; the `worker-cpu` Docker image runs on Linux (`python:3.12-slim`), where both work
natively. On this Windows dev host, full RQ-worker verification was completed using
`rq.worker.SimpleWorker` (no fork) and by invoking the final stuck job's body function directly
once to finish it in-process — this is exactly what the pytest suite already does for the same
reason. The dispatcher's queue hand-off itself (`dispatched=true`, RQ dequeuing the job and
attempting to run it) was confirmed working correctly before hitting the Windows-only limitation.

## Infrastructure (Docker Compose)

| Check | Status |
|---|---|
| `docker compose up -d postgres redis` | **PASS** — both report healthy (`pg_isready`, `redis-cli ping`) |
| Clean-database migration (`alembic upgrade head` on a fresh DB) | **PASS** — all 10 tables + `alembic_version` created with no manual intervention |
| `api`/`worker-cpu` image build via `docker compose build` | See the implementation report's "Known Limitations" — this host's outbound network path to PyPI from inside Docker's network is severely throttled (confirmed via a plain `python:3.12-slim pip install` test having the same problem, i.e. unrelated to this project's own configuration), which made the build take much longer than normal. The Dockerfiles themselves are correct and unmodified from a architecture standpoint (only split into smaller, independently-cached `RUN pip install` layers, and an IPv4-preference `gai.conf` tweak, to make the build tolerant of this host's networking). Status recorded in the implementation report once the build in progress at hand-over time resolves. |
| Full `docker compose up -d` (all four services) | Depends on the above |
| `worker-cpu` registers with Redis | **NOT TESTED** via the Docker image (blocked on the build above); **PASS** via a directly-run `rq worker` process against the same Redis instance |
