# 3. Backend Architecture

## 3.1 Backend folder structure

```
backend/
  app/
    main.py                     # FastAPI app factory, CORS, router mounting
    config.py                   # Pydantic Settings (env-driven: DATABASE_URL, REDIS_URL,
                                 #   JWT_SECRET, MLFLOW_TRACKING_URI, STORAGE_ROOT, ...)
    deps.py                     # get_db, get_current_user, require_admin, get_redis
    api/
      v1/
        router.py                # aggregates all sub-routers under /api/v1
        auth.py                  # /auth/login, /refresh, /logout, /me
        models.py                 # /models/base, /models/trained, /models/options
        datasets.py                # /datasets
        experiments.py              # /experiments, /finetuning/methods
        conversations.py             # /conversations, /comparisons
        documents.py                  # /documents
        observability.py               # /observability/snapshot
        deployments.py                  # /deployments
        dashboard.py                     # /dashboard/overview
        users.py                          # /users (admin)
        settings.py                        # /settings
        jobs.py                             # /jobs/{id} (generic job status lookup)
    models/                      # SQLAlchemy ORM models (one module per table group)
      user.py, base_model.py, trained_model.py, model_version.py,
      dataset.py, dataset_version.py, experiment.py, conversation.py,
      message.py, document.py, deployment.py, job.py, settings.py
    schemas/                     # Pydantic request/response schemas, mirroring
                                 #   frontend/src/app/core/models/*.ts 1:1 (see §3.3)
      user.py, model.py, dataset.py, finetuning.py, chat.py,
      observability.py, deployment.py, common.py (Page[T], ErrorResponse, JobRef)
    services/                    # business logic, DB-agnostic where feasible
      auth_service.py, model_service.py, dataset_service.py,
      experiment_service.py, chat_service.py, observability_service.py,
      deployment_service.py, document_service.py
    repositories/                # thin query layer over SQLAlchemy sessions
      (one per aggregate, mirrors services/)
    workers/
      queue.py                   # RQ Queue/Worker setup, queue names: "default", "gpu"
      jobs/
        dataset_validation.py      # runs in "default" queue (CPU-only)
        model_registration.py       # runs in "default" queue (CPU-only, HF metadata fetch)
        training.py                  # runs in "gpu" queue — the only place PyTorch/
                                      #   Transformers/PEFT/TRL/BitsAndBytes import
        inference.py                  # runs in "gpu" queue — chat replies, comparisons
      ml/
        registry.py                    # adaptation-method registry (see §07)
        lora_runner.py, qlora_runner.py, full_runner.py
        base_runner.py                  # shared loop: tokenize → train → checkpoint → log to MLflow
        hardware.py                      # GPU/VRAM probing (NVML), resource estimation
        document_parser.py               # PDF/DOCX → text chunks (used by documents.py job)
    core/
      security.py                 # JWT encode/decode, password hashing (passlib/bcrypt)
      storage.py                   # local filesystem artifact store abstraction
      mlflow_client.py              # thin wrapper: start_run, log_params, log_metrics, log_model
    db/
      session.py                   # SQLAlchemy engine/sessionmaker
      base.py                       # declarative Base
  alembic/
    versions/                      # migrations, one per schema change
    env.py
  tests/
    unit/                          # service-layer tests, DB mocked or sqlite in-memory
    integration/                   # real Postgres (docker-compose.test.yml) + real Redis
    conftest.py
  pyproject.toml                  # or requirements.txt + requirements-gpu.txt (see §07 — GPU
                                   #   deps are split into their own requirements file so the
                                   #   FastAPI API container never needs to install torch/
                                   #   bitsandbytes at all)
  alembic.ini
  Dockerfile.api
  Dockerfile.worker-cpu
  Dockerfile.worker-gpu
```

**Why GPU deps are split from the API image:** the master prompt requires GPU work to run in
isolated background workers, never in FastAPI request handlers. Taking that one step further, the
**API container doesn't even import torch** — `app/workers/jobs/training.py` and `inference.py` are
only ever imported inside the worker process, so a bug or OOM in PyTorch can never take down the
request-serving process, and the API container's image stays small and CPU-only.

## 3.2 PostgreSQL ER diagram

```
┌──────────────┐        ┌───────────────────┐        ┌────────────────────┐
│    users     │        │    base_models     │        │      datasets       │
├──────────────┤        ├───────────────────┤        ├────────────────────┤
│ id (PK)      │        │ id (PK)            │        │ id (PK)             │
│ email        │        │ name               │        │ name                │
│ password_hash│        │ family             │        │ type                │
│ role         │        │ parameter_count    │        │ format              │
│ status       │        │ source             │        │ validation_status   │
│ created_at   │        │ source_ref         │        │ quality_score        │
│ last_active_at│       │ context_window     │        │ size_bytes           │
└──────┬───────┘        │ added_at           │        │ sample_count         │
       │                └─────────┬──────────┘        │ storage_path         │
       │                          │ 1                  │ created_by (FK users)│
       │                          │                     │ created_at           │
       │ 1                        │ N                   └──────────┬──────────┘
       │                ┌─────────▼──────────┐                     │ 1
       │                │   trained_models    │                     │
       │                ├────────────────────┤                     │ N
       │                │ id (PK)             │           ┌─────────▼──────────┐
       │                │ base_model_id (FK)  │           │  dataset_versions   │
       │                │ name                │           ├────────────────────┤
       │                │ method              │           │ id (PK)             │
       │                │ status              │           │ dataset_id (FK)     │
       │                │ eval_f1             │           │ version_label       │
       │                │ size_bytes          │           │ sample_count        │
       │                │ current_version_id  │◄──┐       │ note                │
       │                │ experiment_id (FK)  │   │       │ storage_path        │
       │                │ created_at          │   │       │ created_at          │
       │                └─────────┬──────────┘    │       └────────────────────┘
       │                          │ 1              │
       │                          │                │ N
       │                          │ N     ┌────────┴────────────┐
       │                ┌─────────▼───────▼───┐                 │
       │                │  model_versions       │                 │
       │                ├──────────────────────┤                 │
       │                │ id (PK)               │                 │
       │                │ trained_model_id (FK) │                 │
       │                │ version_label         │                 │
       │                │ status                │                 │
       │                │ note                  │                 │
       │                │ artifact_path         │                 │
       │                │ mlflow_run_id         │                 │
       │                │ created_at            │                 │
       │                └──────────────────────┘                 │
       │                                                           │
       │ 1                 ┌───────────────────────┐              │
       └──────────────────►│      experiments       │◄─────────────┘
                     N      ├───────────────────────┤   N (dataset_id FK)
                            │ id (PK)                │
                            │ display_id (e.g. EXP-024)│
                            │ name                    │
                            │ created_by (FK users)   │
                            │ base_model_id (FK)      │
                            │ dataset_id (FK)         │
                            │ objective               │  ← TrainingObjective
                            │ adaptation_method       │  ← AdaptationMethod
                            │ task_type               │  ← TaskType
                            │ hyperparameters (JSONB) │
                            │ status                  │  ← TrainingJobStatus
                            │ started_at              │
                            │ completed_at            │
                            │ final_train_loss        │
                            │ final_val_loss           │
                            │ eval_f1, exact_match,    │
                            │  json_validity           │
                            │ peak_vram_gb             │
                            │ adapter_size_mb          │
                            │ seed, learning_rate       │
                            │ mlflow_run_id             │
                            │ job_id (FK jobs)          │
                            └─────────────┬────────────┘
                                          │ 1
                                          │ N
                                ┌─────────▼──────────┐
                                │   loss_points        │
                                ├─────────────────────┤
                                │ id (PK)              │
                                │ experiment_id (FK)    │
                                │ step                  │
                                │ train_loss            │
                                │ val_loss              │
                                └──────────────────────┘

┌──────────────┐     ┌──────────────┐     ┌────────────────┐     ┌──────────────────┐
│ conversations │     │   messages    │     │   documents      │     │    deployments     │
├──────────────┤     ├──────────────┤     ├────────────────┤     ├──────────────────┤
│ id (PK)       │     │ id (PK)       │     │ id (PK)          │     │ id (PK)            │
│ user_id (FK)  │◄────┤ conversation_id│     │ owner_id (FK)    │     │ trained_model_id (FK)│
│ title         │  1 N│ (FK)          │     │ name             │     │ version_id (FK)     │
│ updated_at    │     │ role          │     │ file_type        │     │ environment          │
└──────────────┘     │ content       │     │ size_bytes        │     │ health                │
                      │ content_format │    │ storage_path      │     │ endpoint_path          │
                      │ document_id(FK)│    │ status            │     │ deployed_at             │
                      │ created_at     │    │ uploaded_at        │     │ requests_per_min         │
                      └───────┬────────┘    └──────────┬────────┘     │ avg_latency_ms            │
                              │                          │ N          └──────────────────────────┘
                              └──────────────────────────┘ (messages.document_id → documents.id)

┌──────────────┐     ┌──────────────────────┐     ┌───────────────────────┐
│     jobs      │     │   platform_settings   │     │   file_tombstones       │
├──────────────┤     ├──────────────────────┤     ├───────────────────────┤
│ id (PK)       │     │ id (PK, singleton=1)   │     │ id (PK)                 │
│ kind          │     │ platform_name           │     │ entity_type              │
│ queue         │     │ gpu_acceleration_enabled │     │ entity_id                │
│ status        │     │ mlflow_tracking_url       │     │ storage_uri               │
│ progress_pct  │     │ updated_at                 │     │ status                     │
│ result (JSONB)│     └──────────────────────────┘     │ attempts                    │
│ error         │                                        │ last_error                  │
│ created_at    │                                        │ created_at, updated_at       │
│ started_at    │                                        └─────────────────────────────┘
│ finished_at   │                                        (§5.12 — the reliable deletion
└──────────────┘                                          workflow; no FK to the entity it
                                                           cleans up after, since that row may
                                                           already be deleted by the time the
                                                           cleanup job runs)
```

Relationships in prose:
- `users` 1—N `experiments` (creator), 1—N `conversations`, 1—N `documents`.
- `base_models` 1—N `trained_models`; `trained_models` 1—N `model_versions`; a `trained_models.current_version_id`
  points at the active one (what Model Registry's main row shows; the version-history modal lists all of them).
- `datasets` 1—N `dataset_versions`; `experiments.dataset_id` references `datasets` (not a specific version — the
  wizard picks a dataset, the backend trains on its current/latest version, matching current UI behavior).
- `experiments` 1—N `loss_points` (backs the per-experiment `lossHistory` array; kept as rows rather than a JSON
  blob so Observability's live polling can `INSERT` one row at a time during training).
- `experiments.job_id` and `trained_models` registration both point at rows in `jobs`, the generic async-operation
  tracker also used for dataset upload/validation and model registration.
- `conversations` 1—N `messages`; a `messages.document_id` optionally references `documents` (the attach-a-file
  flow in Chat).
- `deployments` references a specific `model_versions` row, not just a `trained_models` row — so rollback
  (§2.6) is "point the deployment back at the previous `model_versions.id`," a single `UPDATE`.

## 3.3 SQLAlchemy model design — mapping to existing TS interfaces

Every table above is designed by first writing out the TS interface it serves and only then adding the
columns a relational schema needs that the frontend doesn't care about (`id` as UUID, `created_by`,
foreign keys, audit timestamps). None of the frontend-facing fields are dropped or renamed; the
Pydantic response schema in `schemas/*.py` does the `snake_case` (DB) → `camelCase` (TS) conversion at
the API boundary (FastAPI's `alias_generator=to_camel` + `populate_by_name=True`, applied once, so
individual schemas don't hand-write aliases).

Example — `TrainedModelInfo` end to end:

```python
# models/trained_model.py
class TrainedModel(Base):
    __tablename__ = "trained_models"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    display_id: Mapped[str] = mapped_column(unique=True)        # "docutune-invoice-v1" — what the FE calls `id`
    name: Mapped[str]
    base_model_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("base_models.id"))
    method: Mapped[str]
    size_on_disk_label: Mapped[str]                              # stored pre-formatted ("62 MB"), matching the FE field verbatim
    eval_f1: Mapped[float]
    status: Mapped[str]                                           # DeploymentStatus
    experiment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("experiments.id"))
    created_at: Mapped[datetime]
    current_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("model_versions.id"))
```

```python
# schemas/model.py
class TrainedModelInfo(CamelModel):
    id: str                       # = display_id
    name: str
    base_model_id: str            # = base_model.display_id
    base_model_name: str          # = base_model.name (denormalized at read time, not stored twice)
    method: str
    size_on_disk: str
    eval_f1: float
    status: DeploymentStatus
    experiment_id: str
    created_at: date
    version: str                  # = current_version.version_label
    version_history: list[ModelVersionEntry]
```

This produces exactly the JSON shape `ModelRegistryService.getTrainedModels()` already returns from its
hardcoded array — the frontend's `TrainedModelInfo` interface requires zero edits. The same mapping
discipline (table → service-layer assembly → Pydantic schema identical to the existing TS interface) is
applied to every other entity; it is not repeated in full for each one here to avoid duplicating
[02-integration-matrix.md](02-integration-matrix.md), which already lists every field per endpoint.

## 3.4 Pagination, filtering and the shared envelope

`DatasetsComponent` and `ExperimentsComponent` filter/search client-side today over a full, small
in-memory array. The backend introduces one shared envelope so this isn't reinvented per endpoint:

```python
class Page(CamelModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
```

Both components already have small enough datasets (dozens, not thousands, of rows) that a first cut can
request `page_size=200` and keep today's "load once, filter client-side" UX unchanged; server-side
filtering (the `?status=&base_model=&method=&dataset=` query params in §2.3) is there for when the count
grows, not a requirement for the Phase 2 cut to work end-to-end.

## 3.5 Ownership and access control

Every table that represents user-created content carries an explicit owner column, enforced in the
service layer (not just conventionally):

| Table | Owner column | Who can read | Who can write |
|---|---|---|---|
| `conversations`, `messages` | `conversations.user_id` | owner only | owner only |
| `documents` | `documents.owner_id` | owner only | owner only (upload/delete); referenced read-only by any conversation message that attaches it, but a message can only attach a document the *same user* owns — enforced in `chat_service.send_message()`, not just at the API layer |
| `datasets`, `experiments`, `trained_models`, `model_versions`, `deployments`, `base_models` | `created_by` (nullable for seed/system rows) | any admin (these are shared MLOps resources, not personal) | admin only |
| `users` | — (is the owner table) | self (`/auth/me`) + admin (`/users`) | admin only, except a user may not change their own `role` (prevents self-escalation; only a *different* admin can promote/demote) |
| `platform_settings` | — (singleton) | admin | admin |

**Admin vs. normal-user summary**: a normal `user` only ever owns and sees their own `conversations`,
`messages`, and `documents` — never another user's, and never the MLOps resources (`datasets`,
`experiments`, model registry, deployments, platform settings, the users list) regardless of ownership,
because those routes require `require_admin` outright (§6.2 of the security design). There is no
per-row admin/user split *within* the MLOps tables — any admin can see/act on any dataset or experiment,
matching today's UI (the Fine-Tuning Studio has no "my experiments only" filter).

## 3.6 Foreign keys, deletion behavior, unique constraints, indexes

| Relationship | `ON DELETE` | Reasoning |
|---|---|---|
| `trained_models.base_model_id → base_models.id` | `RESTRICT` | A base model with trained children can't be deleted out from under them; delete the trained models (or just stop offering the base model via a `retired` status column) first. |
| `model_versions.trained_model_id → trained_models.id` | `CASCADE` | A version has no independent meaning once its parent trained model is gone. |
| `deployments.version_id → model_versions.id` | `RESTRICT` | Never silently delete a model version that's live in a deployment; the rollback/undeploy flow must run first. |
| `experiments.dataset_id → datasets.id` | `RESTRICT` | Matches the existing `DELETE /datasets/{id}` → `409` behavior already specified in §4.4 of the API spec. |
| `dataset_versions.dataset_id → datasets.id` | `CASCADE` | Versions are owned entirely by their dataset. |
| `messages.conversation_id → conversations.id` | `CASCADE` | Deleting a conversation deletes its messages — there's no UI path to delete a conversation yet, but the constraint is correct regardless. |
| `messages.document_id → documents.id` | `SET NULL` | Deleting a document a past message referenced must not delete the message; the message keeps its text, loses the live attachment link (the frontend's existing optional `DocumentRef` on `ChatMessage` already models "may not have a document"). |
| `loss_points.experiment_id → experiments.id` | `CASCADE` | Pure child rows of their experiment. |
| `experiments.created_by / conversations.user_id / documents.owner_id → users.id` | `RESTRICT` (see §3.8 for the actual account-deletion path, which is a soft-delete, not a hard `DELETE` on `users`, specifically so this constraint never fires in normal operation) | |
| `trained_models.experiment_id → experiments.id` | `RESTRICT` | A registered model's lineage must stay intact. |

**Unique constraints**: `users.email`, `base_models.display_id`, `trained_models.display_id`,
`experiments.display_id`, `datasets.name` (dataset *names* are unique, versions within a dataset are
not — `(dataset_id, version_label)` is unique instead), `(trained_model_id, version_label)` on
`model_versions`, `platform_settings` enforced single-row via a check constraint (`id = 1`).

**Indexes** (beyond primary keys, which are always indexed): `conversations(user_id, updated_at desc)`
and `documents(owner_id, uploaded_at desc)` (the two owner-scoped list queries that run on every page
load of Chat History/Documents); `experiments(status)`, `experiments(dataset_id)`,
`experiments(base_model_id)` (the three filter columns `ExperimentsComponent` queries by);
`loss_points(experiment_id, step)` (range-scanned when rendering a loss chart); `jobs(status, queue)`
(the stale-job recovery sweep in [05 §5.7](05-job-execution-and-state-machine.md) scans this).

## 3.7 Audit history

A single append-only `audit_log` table, not a per-table history table (keeps the schema from doubling
in size, and matches the actual need — "who did what, when," not full row-versioning):

```python
class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))  # null for system/worker actions
    action: Mapped[str]          # "experiment.launch", "deployment.rollback", "user.role_change", "dataset.delete", ...
    entity_type: Mapped[str]
    entity_id: Mapped[str]       # the display_id, so a log line is human-readable without a join
    metadata: Mapped[dict] = mapped_column(JSONB)   # before/after for sensitive changes (e.g. role_change)
    created_at: Mapped[datetime] = mapped_column(index=True)
```

Written by the service layer (not a DB trigger, so the "what changed" metadata can be rich) for every
mutating admin action and every auth-sensitive action (login, logout, role change, account
deactivation). Not exposed in the UI in Phase 2 — this is operational/compliance infrastructure, not a
new screen; a future "Audit Log" admin screen would be strictly additive on top of this table.

## 3.8 Account deletion and data retention

- **Users are soft-deleted**: `users.status` gains a `deactivated` value (alongside existing
  `active`/`invited`). A deactivated user's access tokens are rejected immediately (checked in
  `get_current_user`) and their refresh tokens are revoked (§6.5), but their row — and everything it
  owns (conversations, documents, anything `created_by` references) — is **not** deleted, which is what
  keeps every `RESTRICT` foreign key in §3.6 from ever firing during normal admin actions and keeps
  experiment/model lineage intact for audit purposes.
- **Hard deletion** (a genuine "erase my data" request) is a separate, explicit admin-only operation,
  not exposed as a casual button: it cascades a real user's owned `conversations`/`messages`/`documents`
  (and the underlying files under `STORAGE_ROOT/documents/`), writes one `audit_log` row recording that
  the deletion happened (actor, target, timestamp — not the deleted content), and is blocked with a
  clear error if the user is `created_by` on any `experiments`/`datasets`/`trained_models` row (an admin
  account with MLOps history can be deactivated, not hard-deleted, without first reassigning or deleting
  that history).
- **Dataset/document retention**: no automatic expiry in Phase 2 (nothing in the brief asks for one). A
  deleted dataset's or document's physical file is **not** removed inside the `DELETE` request's
  transaction — a Postgres transaction cannot atomically delete a filesystem artifact. (An earlier draft
  of this document claimed otherwise; that claim was wrong as stated and is corrected here.) Instead the
  request's transaction marks the row deleted and inserts a `file_tombstones` row in the same commit; the
  actual file removal happens asynchronously, reliably, and with retries via the tombstone/cleanup
  workflow in [05-job-execution-and-state-machine.md §5.12](05-job-execution-and-state-machine.md) — the
  one `file_tombstones` table (added to the ER diagram in §3.2) covers documents, datasets, model
  artifacts, and checkpoints uniformly.
- **MLflow artifacts and `model_versions` rows are never deleted by a user-facing action** in Phase 2 —
  only an admin operation outside the API (direct DB/MLflow housekeeping) would do that, specifically to
  keep reproducibility records (§3.9) durable by default.

## 3.9 Reproducibility fields

To make a past `TrainingExperiment` or `CompareResult` reconstructable later, the following are
persisted and were not fully specified in the original architecture doc:

```python
class Experiment(Base):
    ...
    base_model_revision: Mapped[str]       # exact HF revision/commit sha or local file hash, not just "qwen2.5-7b"
    adapter_version_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("model_versions.id"))
    dataset_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset_versions.id"))  # the *specific*
                                            # version trained on, not just the dataset (tightens §3's
                                            # original "trains on the dataset's current version" note —
                                            # the version actually used is now pinned at launch time,
                                            # immutable thereafter, so a later new dataset version never
                                            # silently changes what re-running this experiment would mean)
    hyperparameters: Mapped[dict] = mapped_column(JSONB)   # the full Hyperparameters object, not a summary
    seed: Mapped[int]
    eval_config: Mapped[dict] = mapped_column(JSONB)       # which test split, which metric functions/versions
    mlflow_run_id: Mapped[str]
```

`CompareResult` (base-vs-trained inference) similarly records, per comparison, which `base_model_revision`
and which `model_versions.id` were actually invoked — stored on a new `comparisons` table (one row per
`POST /comparisons`, referenced by its `job_id`) rather than bolted onto `messages`, since a comparison is
not a conversation turn. With `base_model_revision`, `dataset_version_id` (pinned, not "latest"),
`hyperparameters`, `seed`, and `mlflow_run_id` all persisted together on one row, re-running an experiment
or a comparison is a matter of reading that row and resubmitting the same inputs — nothing about the
reconstruction depends on anything that could have silently drifted since (a dataset re-uploaded under
the same name, a base model's "latest" tag moving).
