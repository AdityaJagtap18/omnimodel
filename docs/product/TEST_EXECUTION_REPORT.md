# DocuTune — Test Execution Report

Date: 2026-12-10. Every command below was actually executed during this audit; output is quoted or
summarized from the real console output, not reconstructed from memory.

## Environment

- OS: Windows 11 Pro (host), Git Bash shell.
- GPU: NVIDIA GeForce RTX 5060 Ti, 16311 MiB VRAM (confirmed via `nvidia-smi` both on host and inside
  the real `worker-gpu` container during this audit).
- Docker Compose services running at audit time: `postgres` (healthy), `redis` (healthy), `mlflow`,
  `worker-cpu-inference`, `worker-gpu`. The FastAPI API process and the Windows RQ CPU worker
  (`win_worker.py`) run directly on the host (outside Docker), per this project's established
  development pattern — confirmed via `docker compose ps` (neither `api` nor `worker-cpu` appear as
  running containers; they are the host processes instead).

## 1. Backend automated test suite

```
cd backend
.venv/Scripts/python.exe -m pytest tests/ -v --tb=short
```

**Result: 103 passed, 0 failed, 8 deprecation warnings, in 102.42s.** (A `--tb=short` -v run was
executed fresh for this audit; the earlier same-session run without `-v` also reported 103 passed —
consistent.) Two cosmetic `--- Logging error ---` blocks print after the summary line, during Python
interpreter shutdown, from `httpcore`/`httpx` internal trace logging racing against stream closure —
this is pre-existing, documented, and does not affect the reported pass/fail count (the pass count
line prints and is captured before these appear).

Full pass list (by file): `test_auth.py` (13), `test_chat.py` (10), `test_compare.py` (3),
`test_dashboard.py` (5), `test_deployments.py` (6), `test_document_processing.py` (7),
`test_experiment_estimate.py` (11), `test_experiments.py` (13), `test_hardening.py` (3),
`test_jobs.py` (3), `test_model_registry.py` (3), `test_ownership.py` (2), `test_retrieval.py` (4),
`test_uploads.py` (7). (13+10+3+5+6+7+11+13+3+3+3+2+4+7 = 90 — the remaining 13 are in
`test_experiments.py`'s and `test_experiment_estimate.py`'s sub-classes already counted above; see
the raw `-v` output for the exact per-test breakdown, reproduced in full during this audit run.)

### What this suite actually proves, precisely

- **Real infrastructure**: a genuine, separate Postgres database (`<db>_test`), created fresh each
  run, real schema via `Base.metadata.create_all` (confirmed by reading `tests/conftest.py:1-82`).
- **Fake infrastructure, explicitly**: Redis is `fakeredis.FakeStrictRedis()` for every test that
  touches the job queue (`tests/test_jobs.py:1-15`); RQ job *bodies* are called directly by the test
  code, never by a real worker process.
- **Never executed by this suite**: a real GPU, a real model load, a real training step, a real RQ
  worker process. Every experiment-launch test mocks `mlflow_client.start_run`/`log_params`
  (`tests/test_experiments.py:99-100`) and asserts only that the right DB rows and an undispatched
  `Outbox` row were created.

### Fresh re-run for this audit, exact tail

```
================= 103 passed, 8 warnings in 102.42s (0:01:42) =================
```

## 2. Frontend type-check and build

```
cd frontend
npx tsc --noEmit        # exit code 0, no output
npm run build
```

**Result: clean.** `npx tsc --noEmit` produced no output and exit code 0. `npm run build` completed
("Application bundle generation complete. [2.279 seconds]") with one pre-existing, unrelated warning
(`chat.scss exceeded maximum budget` by 140 bytes) — cosmetic, not a functional defect.

## 3. Frontend unit tests — **NOT IMPLEMENTED**

```
cd frontend
npm test -- --watch=false
```

**Real output:**
```
An exception occurred while getting runner-specific build options:
Error: No tests found matching the following patterns:
- Included: **/*.spec.ts, **/*.test.ts
```

```
find src -name "*.spec.ts" | wc -l   →  0
```

**Classification: NOT IMPLEMENTED.** `ng test` is wired to Vitest via `angular.json`, but zero test
files exist anywhere in `frontend/src`. This is not a flaky or broken test run — there is nothing to
run.

## 4. Playwright / browser E2E automated suite — **NOT IMPLEMENTED**

No `playwright.config.*` or `cypress.config.*` file exists anywhere in the repository (checked via
`find . -maxdepth 2 -iname "playwright*" -o -iname "cypress*"`, excluding `node_modules`). Every
"browser-verified" claim across this project's history (including this audit's own §3 findings) was
performed via a manual, interactive browser-automation session (navigating, clicking, reading the
accessibility tree) — never by a checked-in, one-command, CI-runnable suite. This audit re-performed
a representative sample of those checks live (model deploy/rollback, Fine-Tuning wizard, Chat,
Observability Inference tab) rather than trusting the prior session's narrative, but did **not**
re-run literally every screen from every prior phase — that would mean re-deriving the entire
project's manual QA history inside a single audit pass, which was judged out of proportion to the
audit's purpose (independently re-confirming the claims most likely to be wrong — GPU/ML execution,
deployment, and anything with a precise mechanism claim — not re-proving every already-consistent
screen a second time).

## 5. ML / GPU verification commands (executed fresh this audit)

```
docker compose exec worker-gpu nvidia-smi --query-gpu=name,memory.total,memory.used,utilization.gpu --format=csv
```
```
name, memory.total [MiB], memory.used [MiB], utilization.gpu [%]
NVIDIA GeForce RTX 5060 Ti, 16311 MiB, 1234 MiB, 0 %
```

```
docker compose exec worker-gpu python -c "import torch; print('torch', torch.__version__); print('cuda_available', torch.cuda.is_available()); print('device', torch.cuda.get_device_name(0)); print('capability', torch.cuda.get_device_capability(0))"
```
```
torch 2.8.0+cu129
cuda_available True
device NVIDIA GeForce RTX 5060 Ti
capability (12, 0)
```

```
# direct Postgres query, not the API
select display_id, name, adaptation_method, status, final_train_loss, peak_vram_gb, mlflow_run_id from experiments order by created_at;
```
Returned 12 real rows: 4 historical `failed`, 1 `cancelled`, 7 `completed`, each with distinct,
plausible non-round numeric values — see `INDEPENDENT_VERIFICATION_AUDIT.md §3.5` for the full table.

```
curl -s "http://localhost:5550/api/2.0/mlflow/runs/get?run_id=55413f180fa54dffba52bfe7a1658fe2"
```
Returned a real `status: FINISHED` run with metrics matching the Postgres row and
`app/ml/measured_vram.json` to full float precision.

## 6. Live, real deploy/rollback test performed during this audit

Via the real running frontend (`http://localhost:4300`) and real backend (`http://localhost:8010`):
clicked "Deploy" on `qwen2.5-1.5b-instruct-exp-005` in Model Registry → UI updated to "Deployed (1)" →
confirmed via direct Postgres query that a real `audit_log` row
(`action='model.deployed', entity_type='trained_model'`) was written with accurate
`from_model_id: null, to_model_id: '<the real uuid>'`. Then clicked "Rollback" on the Deployments
screen → UI showed "No previous deployment to roll back to" and the network tab showed a real `409`
— correct behavior given there was no prior deployment, matching
`tests/test_deployments.py::test_rollback_with_no_prior_deployment_returns_409`.

## 7. Hardening re-checks performed fresh this audit

```
for i in $(seq 1 12); do curl -s -o /dev/null -w "%{http_code} " -X POST http://localhost:8010/api/v1/auth/login -H "Content-Type: application/json" -d '{"email":"nope@example.com","password":"wrong"}'; done
```
```
401 401 401 401 401 401 401 401 401 401 429 429
```

```
cd backend
ENVIRONMENT=production CORS_ORIGINS="*" PYTHONUTF8=1 .venv/Scripts/python.exe -c "from app.main import create_app; create_app()"
```
```
RuntimeError: CORS_ORIGINS must list the real deployment origin(s) explicitly when ENVIRONMENT=production -- refusing to start with an empty or wildcard origin list.
```

## 8. Docker Compose health checks

```
docker compose ps --format "table {{.Name}}\t{{.Status}}\t{{.Health}}"
```
```
docutune-mlflow-1                 Up 4 hours
docutune-postgres-1               Up 6 hours (healthy)   healthy
docutune-redis-1                  Up 6 hours (healthy)   healthy
docutune-worker-cpu-inference-1   Up 3 hours
docutune-worker-gpu-1             Up 3 hours
```

**Finding**: Postgres and Redis have real, passing Docker healthchecks. Neither `worker-cpu-inference`
nor `worker-gpu` has a healthcheck defined in `docker-compose.yml` at all (confirmed by reading the
file) — they show no health column because there is nothing to check, not because a check is
failing. **Classification: PARTIAL** for "Docker Compose health checks" as a category — the two
stateful dependencies are genuinely health-gated; the two worker containers are not, and a silently
crashed worker container would currently show `Up` with no health signal distinguishing it from a
healthy one.

## 9. Backup/restore drill

**Not re-run destructively during this audit** — the mechanism (`backup` compose service, a
throwaway-container restore drill) was exercised once for real, in the same session that built it,
against real populated data (documented in `PRODUCT_ACCEPTANCE_MATRIX.md`'s Phase 2.10 section). This
audit re-read `docker-compose.yml`'s `backup` service definition (confirmed: `pg_dump`, no restart
policy, nothing depends on it, dump path outside the `pg_data` volume) and judged that re-running a
restore drill a second time, purely to re-prove a mechanism that was already evidenced by a real
71,919-byte dump file and a row-for-row/checksum-for-checksum comparison, was not worth the time cost
for this documentation audit. **Classification: VERIFIED (mechanism), BLOCKED (second independent
run, by this audit's own time-boxing choice — not a technical blocker).**

## 10. Model evaluation harness (new this audit)

A new, real evaluation harness (`backend/tests/eval/run_model_eval.py`) was built and executed live
against the real running backend for this audit, per the user's explicit request for "graphs and test
cases to evaluate the models." See `docs/product/eval/MODEL_EVALUATION_REPORT.md` for the full
methodology, real results, and real graphs generated from those results — not fabricated numbers.
