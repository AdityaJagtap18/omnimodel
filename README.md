# OmniModel

**One platform. Your enterprise models.**

![Backend](https://img.shields.io/badge/backend-FastAPI%20%2B%20PostgreSQL-009688)
![Frontend](https://img.shields.io/badge/frontend-Angular%2022-dd0031)
![GPU](https://img.shields.io/badge/inference-local%20CUDA-76b900)
![License](https://img.shields.io/badge/license-MIT-blue)

An enterprise AI model lifecycle platform: register base models, fine-tune them on your own data
(full fine-tuning, LoRA, QLoRA), evaluate and compare them, deploy the best-performing version, and
observe real training and inference telemetry. Built as an Angular frontend and a FastAPI /
PostgreSQL (pgvector) / Redis backend, with real local GPU-backed training and inference.

Document processing and retrieval-augmented chat are one capability of the platform, not the whole
product — see [docs/product/OMNIMODEL_PRODUCT_OVERVIEW.md](docs/product/OMNIMODEL_PRODUCT_OVERVIEW.md)
for the full capability set.

Current state: all core lifecycle stages (model registration, dataset upload, fine-tuning, model
comparison, deployment, observability, document/RAG chat) are implemented and run against real
Postgres, real Redis/RQ, and a real local GPU — see
[docs/product/INDEPENDENT_VERIFICATION_AUDIT.md](docs/product/INDEPENDENT_VERIFICATION_AUDIT.md) for
an independently re-verified, evidence-based account of what's real versus what's known-limited, and
[docs/product/REMAINING_WORK.md](docs/product/REMAINING_WORK.md) for open items. This repository was
previously developed under the name "DocuTune" — see
[docs/product/REBRANDING_MIGRATION.md](docs/product/REBRANDING_MIGRATION.md) for exactly what changed
and what was deliberately left alone (internal infra identifiers, historical documents).

## Screenshots

| | | |
|---|---|---|
| ![Admin overview](docs/screenshots/02-admin-overview.jpg) | ![Fine-tuning setup](docs/screenshots/03-finetuning-setup.jpg) | ![Experiment comparison](docs/screenshots/05-experiment-comparison.jpg) |
| Admin overview | Fine-tuning setup | Experiment comparison |
| ![Model registry](docs/screenshots/06-model-registry-base.jpg) | ![Observability](docs/screenshots/08-observability.jpg) | ![Chat / RAG](docs/screenshots/09-chat.jpg) |
| Model Hub | Observability | Document chat (RAG) |

More in [`docs/screenshots/`](docs/screenshots/).

## Project layout

```
backend/     FastAPI app, SQLAlchemy models, Alembic migrations, RQ workers, pytest suite
frontend/    Angular 22 application (standalone components, signals, zoneless)
docs/        Architecture docs (docs/backend/01-11), phase reports (docs/phase-2/), and
             product/audit documentation (docs/product/)
docker-compose.yml   Postgres (pgvector) + Redis + MLflow + GPU/CPU-inference workers
```

## Running it

### Docker Compose (stateful services + workers)

```powershell
docker compose up -d
```

Brings up Postgres (`pgvector/pgvector:pg16`, host port **5439**), Redis (host port **6389**),
MLflow (host port **5550**), the `worker-gpu` RQ worker (real CUDA training/inference, requires an
NVIDIA GPU + the NVIDIA Container Toolkit), and `worker-cpu-inference` (a CPU-only fallback worker
for small-model chat/compare requests so they don't queue behind an active GPU training run).

Health check (once the API is also running — see below): `curl http://localhost:8010/health` →
`{"status": "ok"}`.

### Backend API (run directly on the host, for local development)

```powershell
cd backend
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt -r requirements-test.txt
copy .env.example .env   # then edit DATABASE_URL/REDIS_URL to match the ports above

.venv\Scripts\python.exe -m alembic upgrade head
.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8010
```

On Windows, also run the CPU-side RQ worker (document parsing, embeddings, validation jobs) on the
host, alongside the Dockerized GPU/CPU-inference workers:

```powershell
cd backend
.venv\Scripts\python.exe win_worker.py
```

Run the test suite (uses a separate, auto-created `<db>_test` database — never the one above):

```powershell
.venv\Scripts\python.exe -m pytest tests/ -v
```

### Frontend

```powershell
cd frontend
npm install
npm start
```

Serves on `http://localhost:4300` (see `.claude/launch.json` / `angular.json`), pointed at
`http://localhost:8010/api/v1` via `src/environments/environment.development.ts`. Production build:

```powershell
npm run build -- --configuration=production
```

## Sample data & PDF reports

- [`docs/product/sample_datasets/`](docs/product/sample_datasets/) — one small, real example JSONL
  dataset per Evaluation Lab task type (question answering, information extraction, classification,
  RAG), in the exact format the dataset-upload API expects. Upload one and launch a run to see the
  Evaluation Lab end to end without preparing your own data first.
- [`docs/product/pdf/`](docs/product/pdf/) — PDF copies of every document below, for reading or
  sharing outside a Markdown renderer.

## Documentation

- `docs/product/OMNIMODEL_PRODUCT_OVERVIEW.md` — product identity, positioning, and capability map.
- `docs/product/MODEL_LIFECYCLE.md` — the registration → customization → evaluation → deployment →
  observability lifecycle, and what model lineage is actually tracked.
- `docs/product/OMNIMODEL_EVALUATION_FRAMEWORK.md` — the Evaluation Lab's architecture: dataset
  formats, evaluation modes, the metric registry, and statistical comparison methodology.
- `docs/product/EVALUATION_METRIC_REFERENCE.md` — every implemented metric, its formula, required
  inputs, and what it does and doesn't tell you.
- `docs/product/REBRANDING_MIGRATION.md` — the DocuTune → OmniModel rename: what changed, what was
  deliberately left as internal infrastructure, and how live data (MLflow history, admin settings)
  was preserved.
- `docs/product/IMPLEMENTATION_ACCEPTANCE_REPORT.md` — the evidence-based status of every capability
  in this rebuild (VERIFIED / PARTIAL / NOT IMPLEMENTED / BLOCKED), not a claim of completeness.
- `docs/backend/01-11` — the full, long-term backend architecture and integration matrix (written
  under the product's former name; architecture described is current).
- `docs/product/PRODUCT_ACCEPTANCE_MATRIX.md`, `docs/product/INDEPENDENT_VERIFICATION_AUDIT.md`,
  `docs/product/PRD_VS_IMPLEMENTATION_MATRIX.md`, `docs/product/TEST_EXECUTION_REPORT.md`,
  `docs/product/REMAINING_WORK.md`, `docs/product/AUDIT_EXECUTIVE_SUMMARY.md` — the independent
  verification audit of the application as it stood before this rebrand/evaluation-framework pass.

## License

MIT — see [LICENSE](LICENSE).
