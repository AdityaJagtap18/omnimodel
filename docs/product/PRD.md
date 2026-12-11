# DocuTune — Product Requirements Document

Date: 2026-12-10
Status: describes the application as built and live-verified at the end of the Phase 2.x
engineering effort (`docs/backend/09-implementation-roadmap.md`, Phases 2.0–2.10, all complete).
This is a **retroactive, as-built PRD**: every feature below reflects real, running
functionality confirmed end-to-end against the live backend, not a proposal. For the
phase-by-phase evidence behind each claim, see `docs/product/PRODUCT_ACCEPTANCE_MATRIX.md`.

## 1. Summary

DocuTune is an internal platform for fine-tuning small/medium open-weight language models on an
organization's own documents and datasets, then using the resulting models through a
document-grounded chat interface. It has two audiences in one application: **admins**, who
register base models, manage datasets and documents, run fine-tuning experiments, compare model
outputs, and deploy a trained model; and **end users**, who chat with a deployed model against
their own uploaded documents, with answers grounded in real retrieved passages and cited back to
their source.

## 2. Problem statement

Teams that want a model fine-tuned on their own domain (invoices, contracts, support tickets,
internal docs) otherwise need to stitch together a training pipeline, an experiment tracker, a
retrieval layer, and a chat UI from separate tools, with no single place to go from "raw
documents" to "a trained model I can actually talk to and trust the answers from." DocuTune is
that single place, scoped to a single organization's own GPU hardware rather than a hosted
third-party fine-tuning service.

## 3. Goals

- Let an admin go from an uploaded dataset to a real trained model (QLoRA, LoRA, or full
  fine-tuning) without hand-written training scripts.
- Let an admin compare two models' real outputs on the same prompt before deciding which to
  deploy.
- Let an end user chat with a deployed model and get answers grounded in their own documents,
  with citations back to the specific source document and page.
- Never show the user a number, chart, or state that the backend did not actually produce —
  an honest "not available" is always preferred to a fabricated one (this governed every
  engineering decision across Phases 2.0–2.10; see Non-goals and Known limitations below for
  where that honesty currently shows up as an empty state rather than a feature).
- Run on a single organization's own hardware (one GPU, Dockerized), not a multi-tenant SaaS.

## 4. Non-goals

- **Not** a multi-tenant SaaS product; there is one deployed organization per installation, and
  the single GPU worker assumes one training or inference job running at a time (concurrent
  requests queue in strict FIFO order rather than running in parallel — load-tested in Phase
  2.10).
- **Not** a model-serving platform with its own public inference endpoint, autoscaling, or
  canary rollout. "Deploy" means: mark a trained model as the one the Chat screen uses next,
  with an audit trail and one-click rollback — not a separate serving layer.
- **Not** a dataset-quality/profiling tool (train/val/test split, data-quality scoring, version
  history) — explicitly out of scope for this phase (see Known limitations).
- **Not** a benchmark-grade model evaluator: Comparison Lab reports exact-match/F1/JSON-validity
  only when a prompt happens to carry machine-checkable ground truth; most ad hoc comparisons
  show real latency and token counts only, honestly, rather than inventing a score.

## 5. Users

| Persona | Role | What they do |
|---|---|---|
| **Admin** | `admin_guard`-gated | Registers base models (HuggingFace refs), uploads/manages datasets, configures and launches fine-tuning experiments, reviews training telemetry, compares model outputs, deploys/rolls back trained models, manages users and platform settings, and watches real inference telemetry. |
| **End user** | `auth_guard`-gated | Uploads their own documents, chats with the currently deployed model with retrieval-grounded citations, runs ad hoc side-by-side model comparisons, and browses their own chat history. |

## 6. Feature scope (as built)

Every row below is `VERIFIED` per the acceptance matrix: real UI, real API, real database state,
and a real end-to-end browser test against the live backend — not merely "the endpoint exists."

### 6.1 Admin surface (`/admin/*`)

- **Model Registry** (`/admin/models`) — register a base model by its HuggingFace ref; the
  registration runs as a real background job. Lists base and trained models.
- **Datasets** (`/admin/datasets`) — upload, list, view, delete datasets; upload triggers a real
  validation job (real parse + row count), not a stub.
- **Fine-Tuning Studio** (`/admin/finetuning`) — a 4-step wizard (Setup → Configure → Resources →
  Review) that launches a real training job on the GPU worker:
  - Setup: name, base model, description, adaptation method (Full, LoRA, QLoRA; DoRA and rsLoRA
    are honestly shown as "Planned," not offered as if real), task type, dataset.
  - Configure: real hyperparameters (learning rate, epochs, batch size, LoRA rank/alpha/dropout,
    warmup ratio, max sequence length).
  - Resources: a real VRAM/duration/disk estimate and GPU-compatibility check, computed from an
    NVML query of the actual GPU plus measured figures from prior real runs of the same
    base-model/method pairing where available (falls back to a labeled static estimate
    otherwise — the UI distinguishes "measured" from "estimated").
  - Review → Launch: queues a real RQ job on the single-worker `gpu` queue; the experiment trains
    for real and reaches `completed`/`failed`/`cancelled` based on what actually happened.
- **Experiments** (`/admin/experiments`) — lists real experiments with real status, real loss
  history, and a real cancel action for queued/running runs.
- **Comparison Lab** (`/admin/comparison`, mirrored for end users at `/app/compare`) — runs the
  same prompt against two real models and shows real latency/token counts for both; exact-match/
  F1/JSON-validity are shown only when the prompt actually carries machine-checkable ground
  truth, with an honest "no automated evaluation metrics yet" fallback otherwise. Results are
  intentionally ephemeral (not persisted) — this is an ad hoc comparison tool, not an experiment
  record.
- **Observability** (`/admin/observability`) — Training tab shows the real loss curve of the
  most relevant current/recent experiment; Inference tab shows real aggregate chat-inference
  telemetry (request count, average latency, average tokens, the 10 most recent real requests),
  scoped to Chat (Compare Lab's ad hoc runs aren't persisted to aggregate into this). Model Drift
  and Alerts remain honest "unavailable" states — they need a reference dataset and a live
  inference endpoint/alerting rule engine that don't exist in this phase.
- **Deployment** (`/admin/deployments`) — deploys a trained model (pointer swap, demotes the
  previously deployed one) and supports one-click rollback; every deploy/rollback writes exactly
  one real audit-log row.
- **Users & Access** (`/admin/users`) — invite, list, and deactivate real user accounts;
  deactivation immediately blocks login.
- **Settings** (`/admin/settings`) — platform-level settings (e.g. platform name), persisted in a
  real singleton row and confirmed to survive a hard page reload.
- **Overview** (`/admin/overview`) — real counts (registered models, datasets, running training
  jobs, deployed models) and a real table of the 5 most recent experiments.

### 6.2 End-user surface (`/app/*`)

- **Chat** (`/app/chat`) — real conversation list and message history (persisted server-side,
  survives a full page reload), real model selection, document attach with real upload + processed
  status polling, real generation against the selected model, and real citations (document name +
  page) when the answer drew on retrieved document chunks.
- **Compare Models** (`/app/compare`) — the end-user-facing mirror of Comparison Lab, same real
  behavior and same honest metrics fallback.
- **Documents** (`/app/documents`) — upload, list, detail (with real chunk preview), delete;
  upload runs a real extraction + chunking + embedding pipeline (pypdf/python-docx + a real
  sentence-embedding model into pgvector).
- **Chat History** (`/app/history`) — lists all of the user's real conversations with their real,
  correct per-conversation message count.

### 6.3 Cross-cutting

- **Retrieval-augmented generation**: document chunks are embedded (pgvector, cosine similarity)
  at upload time; chat inference retrieves real relevant chunks for a question and cites them.
- **Audit log**: every admin mutation (deploy, rollback, user invite/deactivate, settings change)
  writes a real, accurate audit row.
- **Hardening** (Phase 2.10): rate limiting (120 req/60s general, 10 req/60s on login/register
  only — not on token refresh), a startup guard that refuses to boot with wildcard CORS in
  production, structured JSON request logging, and a verified backup/restore mechanism for the
  Postgres database and document storage volume.

## 7. System overview

- **Frontend**: Angular (signals-based services, one per domain), talking to the backend over
  `/api/v1/*`.
- **Backend**: FastAPI, with routers for `auth`, `conversations` (chat), `compare`, `dashboard`,
  `datasets`, `documents`, `experiments`, `finetuning`, `jobs`, `models`, `admin/users`,
  `admin/settings`.
- **Data**: Postgres with `pgvector` for embeddings; an outbox/idempotency pattern for reliable
  background job dispatch.
- **Workers**: Redis-backed RQ queues — a CPU queue for parsing/chunking/embedding/validation, a
  single-worker GPU queue for training and model inference (chat/compare), serializing
  concurrent requests rather than running them in parallel.
- **Experiment tracking**: MLflow, for real training-run metadata.
- **Auth**: cookie-based session with CSRF protection and silent token refresh.

## 8. Success metrics / acceptance criteria

This PRD's features are considered done because each one already passed the bar set in
`docs/product/PRODUCT_ACCEPTANCE_MATRIX.md`: a real browser test against the live backend, with
database state inspected directly where relevant, not merely "the endpoint responds 200." The
matrix is the living record of current status; this document should be treated as describing a
snapshot of a system that already meets that bar, not a target still being chased.

## 9. Known limitations / explicitly out of scope

- **Dataset profiling** (train/val/test split, data-quality score, version history, content
  preview) — not built. The Datasets screen shows an honest "Profiling not available yet" state.
- **DoRA / rsLoRA** adaptation methods — listed in the UI as "Planned," not selectable; only
  Full, LoRA, and QLoRA actually train.
- **Model Drift monitoring and Alerts** (Observability tabs) — need a reference dataset and a
  live alerting rule engine that don't exist yet; shown as honest "unavailable" states.
- **Comparison Lab results are not persisted** — by design, not oversight; there is no
  comparison-run history to browse.
- **Deployment is a pointer, not a serving layer** — "deploying" a model points Chat at it; it
  does not stand up an independent, scalable inference endpoint.
- **Single-GPU, single-tenant assumption** — concurrent training/inference requests queue
  rather than run in parallel; this was load-tested and confirmed to queue correctly rather than
  fail, but it is not a scaling story.

## 10. References

- `docs/backend/09-implementation-roadmap.md` — the phase-by-phase engineering plan this product
  was built against.
- `docs/product/PRODUCT_ACCEPTANCE_MATRIX.md` — the living, continuously-updated record of what
  has actually been verified, phase by phase.
- `docs/product/FULL_APPLICATION_AUDIT.md` — the Phase Zero snapshot of where the codebase stood
  before this engineering effort began (historical; not current status).
- `docs/FRONTEND_IMPLEMENTATION_REPORT.md` — the original Phase 1 frontend-only build report
  (historical; predates any real backend).
