# 5. Job Execution, Redis/RQ, and MLflow Integration

## 5.1 Why polling, not WebSockets, for the first cut

Observability, chat replies, comparisons, dataset validation, and training progress are all "start
something, check back" operations. A WebSocket/SSE push channel is a better long-term UX but adds a
second connection-management concern (auth-over-WS, reconnect, Angular zoneless-signal bridging) that
the brief doesn't ask for. The roadmap in [09](09-implementation-roadmap.md) keeps a polling-based first
cut and flags live-push as an explicit, separate, later enhancement — not something to build now and
have sit untested.

Frontend polling interval guidance (so no screen hammers the API):
- Training/experiment status while `queued`/`running`: every 3–5s (`ObservabilityComponent`,
  `OverviewComponent`'s running-experiments row).
- Dataset validation while `processing`: every 2s, same cadence the mock's `setTimeout` already implies.
- Chat reply / comparison while job is pending: every 1–1.5s (short-lived, user is actively waiting).
- All polling stops immediately once status leaves a non-terminal state, and when the component unmounts
  (Angular `DestroyRef` / effect cleanup).

## 5.2 Queue topology

Two RQ queues, two kinds of worker container (see [08-docker-architecture.md](08-docker-architecture.md)):

| Queue | Worker | Runs | Hardware |
|---|---|---|---|
| `default` | `worker-cpu` (can scale to N replicas) | dataset validation, document parsing, model-metadata registration, deployment rollback bookkeeping | CPU only |
| `gpu` | `worker-gpu` (exactly 1 replica — one physical GPU) | training runs, chat/comparison inference | CUDA |

The `gpu` queue is deliberately single-concurrency: RQ's `Worker(queues=["gpu"], ...)` processes one job
at a time, so a training run and an inference request never contend for the same 16GB of VRAM
simultaneously. A second, later GPU (or a cloud burst worker) would just be a second `worker-gpu`
replica — no code change, since the GPU is never addressed except through "the job currently holding it."

## 5.3 Job state machine

```
   queued ──► running ──► completed
      │           │
      │           ├──► failed
      │           │
      └──► cancelled ◄──┘ (cancel requested while queued or running)
```

- **`queued`**: row inserted in `jobs` (and in `experiments` for training jobs) at `POST` time, before
  `queue.enqueue(...)` is even called, so a request that crashes between DB write and enqueue is visible
  as a stuck `queued` row rather than silently lost (a reconciliation sweep, run on worker startup,
  re-enqueues any `queued` job with no live RQ job id).
- **`running`**: set by the worker function itself, first line of the job, before doing any real work.
  `progress_pct` is updated periodically during training (every N steps) directly from inside the training
  loop, not inferred.
- **`completed`** / **`failed`**: set by the worker in a `try/finally`. A `failed` job always has
  `error` populated with a short, user-safe message (never a raw stack trace — full tracebacks go to
  the worker's own logs only).
- **`cancelled`**: `POST /experiments/{id}/cancel` sets a `cancel_requested` flag the job polls at
  checkpoint boundaries (every N steps, after each `trainer.save_checkpoint()`) — RQ has no built-in
  cooperative cancellation, so this is implemented as a flag check, not `job.cancel()` (which only works
  for jobs that haven't started yet).

Every async endpoint in [04-api-specification.md](04-api-specification.md) returns a `JobRef` immediately
and the entity itself (dataset/experiment/deployment/etc.) carries its own denormalized `status` field
that mirrors the job's — the frontend's existing components already read `dataset.validationStatus` /
`experiment.status` directly, so they poll the *entity* endpoint (`GET /datasets/{id}`,
`GET /experiments/{id}`) rather than needing to also know about `/jobs/{id}`; `/jobs/{id}` exists for the
handful of operations with no natural owning entity (model registration before a `BaseModelInfo` row
exists, deployment rollback).

## 5.4 Training job lifecycle in detail

1. `POST /experiments` validates the `ExperimentDraft` (hyperparameters vs. adaptation method, dataset
   exists and is `valid`, base model exists), calls `ml/hardware.py`'s resource estimator — if
   `estimatedVramGb` exceeds what `nvidia-smi`/NVML currently reports as free, the request is rejected
   with `422 {code: "vram_insufficient"}` **before** a row is even created, not discovered mid-training.
2. An `experiments` row is inserted with `status="queued"`, an MLflow run is created
   (`mlflow_client.start_run()`, tags include `display_id`, `adaptation_method`, `objective`), and
   `training.run_experiment.delay(experiment_id)` is enqueued on the `gpu` queue.
3. The `gpu` worker picks it up: sets `status="running"`, loads the base model (quantized per
   `quantizationBits` if `lora`/`qlora`), builds a PEFT adapter config from the resolved `AdaptationMethod`
   (§07's registry — this is the one place that *rejects* `dora`/`rslora` at runtime with a clear
   "not implemented" error if somehow requested, as a defense-in-depth backstop to the API-level
   `implemented` check), and runs the training loop via `TRL`'s `SFTTrainer` (or the relevant trainer for
   the objective — DPO/ORPO paths are stubbed to the same "not implemented" guard until built).
4. Every N steps: append a `loss_points` row, `PATCH` the experiment's `peak_vram_gb` from NVML,
   `mlflow_client.log_metrics({...}, step=i)`.
5. On completion: adapter saved under the artifact store (§5.5), a `model_versions` row created, MLflow
   run ends, `experiments.status="completed"`, final eval metrics computed against the dataset's test
   split and written to the row.
6. On any unhandled exception: `status="failed"`, `error` set, MLflow run marked `FAILED`, GPU memory
   freed in a `finally` (`torch.cuda.empty_cache()`), job released for the next item in the `gpu` queue.

## 5.5 Artifact storage design

```
STORAGE_ROOT/
  datasets/{dataset_id}/{version_label}/data.jsonl
  documents/{document_id}/{original_filename}
  models/adapters/{trained_model_id}/{version_label}/        # PEFT adapter weights (small, 10s of MB)
  models/full/{trained_model_id}/{version_label}/            # full fine-tune weights, only when method=full
  mlflow/                                                     # MLflow's own artifact root, same volume
```

- Local filesystem for Phase 2 (per the brief's "local file/artifact storage" requirement) — a single
  `core/storage.py` abstraction (`save(path, bytes) -> uri`, `open(uri) -> stream`) so swapping to S3/MinIO
  later is a one-file change, not a rewrite.
- `STORAGE_ROOT` is a Docker named volume mounted into the API container (for upload writes) and both
  worker containers (for read during training/inference), never baked into an image layer.
- Dataset files and document uploads are validated for type/size **before** being written under
  `STORAGE_ROOT` (reject before persist, not persist-then-reject).
- **Deleting** a file under `STORAGE_ROOT` is never done synchronously inside the same request/
  transaction that deletes its DB row — see §5.12, added in this revision, which is the actual reliable
  deletion design. (An earlier draft of this document said deletion was "synchronous with the DB
  transaction committing"; that was incorrect as stated, since a filesystem write/delete cannot
  participate in a Postgres transaction, and is corrected by §5.12.)

## 5.6 MLflow integration

- One MLflow tracking server (its own Compose service, SQLite or the same Postgres instance as its
  backend store — Postgres chosen for consistency, one DB engine to operate) with a filesystem artifact
  root on the same `STORAGE_ROOT` volume under `mlflow/`.
- `core/mlflow_client.py` wraps the four calls the worker needs (`start_run`, `log_params`,
  `log_metrics`, `log_model`/`log_artifact`) so `workers/jobs/training.py` never talks to the MLflow SDK
  directly — keeps the worker testable without a live MLflow server (mock the wrapper in unit tests).
- `experiments.mlflow_run_id` and `model_versions.mlflow_run_id` are stored so the (future) "open in
  MLflow" link the Experiment Comparison or Model Registry screens could grow is a straight lookup, not a
  search. No such link exists in the UI today — this is forward-compatible storage, not a new feature
  being snuck in.
- MLflow's own UI (port 5000 by default) is reachable directly by an admin outside the DocuTune UI for
  anyone who wants raw run comparison; `SettingsComponent`'s existing (currently decorative)
  `mlflowTrackingUrl` field becomes the real, editable value of `platform_settings.mlflow_tracking_url`.

## 5.7 Reliable enqueue: transactional outbox

The failure mode the original design left open: `POST /experiments` writes the `experiments` row, then
calls `queue.enqueue(...)` — if the process dies between those two statements (or Redis is briefly
unreachable), the row exists as `queued` forever with no job behind it. Fixed with a transactional
outbox:

1. Within the **same DB transaction** that inserts the `experiments` (or `datasets`, `documents`,
   `deployments`) row, insert a row into a generic `outbox` table: `{id, job_kind, payload JSONB,
   dispatched: bool = false, created_at}`.
2. A lightweight dispatcher — either a tiny asyncio loop inside the API process or a dedicated
   `outbox-dispatcher` command run by `worker-cpu` — polls `outbox WHERE dispatched = false ORDER BY
   created_at LIMIT 50` every ~500ms, calls `queue.enqueue(job_kind, payload)` for each, and marks it
   `dispatched = true` **only after** RQ confirms the enqueue.
3. Because the entity row and the outbox row commit atomically, "the row says queued" and "a job will
   eventually be enqueued for it" can never disagree for longer than one dispatch cycle (≤1s), even
   across an API process crash.

This adds one table and one small background loop; it is the standard, minimal fix for "HTTP handler
writes to two systems (Postgres + Redis) that don't share a transaction," not a message-broker
replacement — Redis/RQ stays exactly as designed in §5.2.

## 5.8 Idempotent job execution and duplicate-job prevention

- Every outbox-dispatched job carries the **outbox row's id** as its idempotency key, passed through as
  the RQ job id (`queue.enqueue(fn, payload, job_id=str(outbox_row.id))`). RQ refuses to enqueue a second
  job with an id already present in the queue/registry, so a dispatcher that double-reads an
  not-yet-marked-dispatched row (a race at step 2 above) cannot create two jobs for the same row.
- Inside each job function, the **first statement** re-checks the owning entity's current status
  (`if experiment.status != "queued": return` — already running/completed/cancelled means some other
  worker or a retry already handled it) before doing any real work. This makes the job body itself
  idempotent even if RQ's own dedup is ever bypassed (e.g. a manual re-enqueue during an incident).
- Dataset validation and document parsing jobs additionally hash the uploaded file
  (`sha256`) and store it on the entity row; a second upload with an identical hash for the same owner is
  flagged as a likely duplicate in the response (`409` with a `code: "duplicate_upload"` and a pointer to
  the existing entity) rather than silently reprocessing the same file twice.

## 5.9 Retry policy and exponential backoff

Distinguish **transient** failures (DB connection blip, MLflow temporarily unreachable, a HF Hub rate
limit) from **permanent** ones (malformed dataset, VRAM-insufficient config, an adapter that fails to
build because the requested method truly isn't implemented):

- RQ's built-in `Retry(max=3, interval=[10, 60, 300])` is applied to the CPU-queue jobs (dataset
  validation, document parsing, model registration) — three attempts, 10s/60s/300s backoff.
- The GPU `training`/`inference` jobs use a **custom**, narrower retry: only a specific, recognized set
  of transient CUDA/driver errors (e.g. a one-off NVML read failure, a transient OOM that clears after
  `torch.cuda.empty_cache()` and a short wait) triggers one retry with a 30s backoff; anything else
  (a real OOM at a consistent batch size, a missing model file, an unimplemented-method guard tripping)
  fails immediately with `status="failed"` and a clear `error` — retrying a deterministic failure just
  wastes the single GPU slot's time.
- A job that exhausts its retries is marked `failed`, not left `running`/`queued` — the state machine in
  §5.3 has no "retrying" state visible to the frontend; retries happen inside one job attempt's
  lifecycle, so `GET /experiments/{id}` always shows one of the five states already in `TrainingJobStatus`.

## 5.10 Stale-job recovery and worker-crash handling

- Every `jobs`/`experiments` row that enters `running` records `started_at` and the worker's process id
  (`locked_by`). A **reconciliation sweep**, run on every worker container's startup and additionally on
  a 60s timer in `worker-cpu` (cheap, CPU-only), finds rows `WHERE status = 'running' AND started_at <
  now() - heartbeat_timeout` with no matching live RQ job (RQ's own job registry is the source of truth
  for "is this actually still executing") and marks them `failed` with `error = "worker crashed or was
  killed; no heartbeat"`.
- **Heartbeat**: the GPU training job updates `experiments.last_heartbeat_at` every N steps (the same
  cadence it already writes `loss_points`, §5.4 step 4) — `heartbeat_timeout` for training jobs is set
  generously (e.g. 5 minutes) since a single training step on a 7B model can legitimately take a while;
  CPU jobs (dataset validation) use a much shorter timeout (30s) since they're expected to be fast.
- If `worker-gpu`'s container is killed mid-training (OOM-killed by Docker, host reboot, `docker compose
  down`), on restart it runs the same reconciliation sweep before pulling a new job from the `gpu` queue
  — so a crash leaves a cleanly `failed` experiment (with partial `loss_points` preserved for
  post-mortem) rather than a row stuck `running` forever, and the single GPU slot is never left
  artificially "busy" by a dead job.
- Partially-written artifacts from a crashed run (an incomplete checkpoint under
  `models/adapters/{id}/{version}/`) are left in place but the corresponding `model_versions` row is
  never created for a `failed` experiment — so a crashed run can never appear as a usable model in the
  registry; cleanup of the orphaned directory is a manual/ops concern in Phase 2, not an automated GC.

## 5.11 Cancellation semantics (expanded)

Refining §5.3's original cooperative-flag design with the specifics requested:

- `POST /experiments/{id}/cancel` is valid for `queued` and `running` states only (`409` otherwise, with
  the current status in the error body).
- **If `queued`**: the outbox/RQ job may not have started yet. Cancel sets `status="cancelled"`
  immediately and additionally calls RQ's `job.cancel()`, which successfully prevents a not-yet-started
  job from ever running. No GPU time is consumed.
- **If `running`**: cancel sets a `cancel_requested=true` flag on the `experiments` row (not on the RQ
  job, which RQ cannot stop mid-execution). The training loop checks this flag at the same checkpoint
  boundary where it already writes `loss_points`/heartbeats (§5.4 step 4) — worst-case latency between
  "user clicks Cancel" and the job actually stopping is one checkpoint interval, surfaced in the UI as
  the experiment staying `running` with a "Cancelling…" micro-state (a new, small, additive bit of UI:
  `TrainingJobStatus` gains no new enum value — the frontend infers "cancelling" purely from
  `status === 'running' && cancelRequested === true`, a new boolean the `TrainingExperiment` response
  already has room to add without disturbing the existing status badge logic).
- On seeing the flag, the job saves a final checkpoint (so a cancelled-but-partially-trained adapter is
  still inspectable, even though no `model_versions` row promotes it to the registry automatically),
  frees GPU memory, and sets `status="cancelled"` itself — the API-level cancel call never flips the
  terminal status directly for a running job, to avoid a race between the API process writing
  `"cancelled"` and the worker simultaneously writing `"completed"` if the job finishes in the same
  instant the cancel request arrives. The worker's write always wins because it alone transitions out of
  `running`.

## 5.12 Reliable file deletion: tombstone/outbox cleanup

> **Revision note (post-review):** a Postgres `DELETE` and a filesystem `unlink()` cannot share a
> transaction — one of three bad things happens if deletion is written naively: the DB row is deleted
> but the file is orphaned (if the file delete fails or the process crashes between the two), the file is
> deleted but the DB row survives (pointing at nothing, producing a 500 on next read), or — worse — a
> request crash leaves them inconsistent in a way nothing ever notices or retries. The fix is the same
> tombstone + outbox shape already used for reliable *creation* in §5.7, applied to deletion, and it
> applies uniformly to **documents, datasets, model artifacts (adapters and full weights), and
> checkpoints** — anything with a row in Postgres and a file under `STORAGE_ROOT`.

**Schema**: one shared table, not one per entity type, since the cleanup logic is identical regardless
of what's being deleted:

```python
class FileTombstone(Base):
    __tablename__ = "file_tombstones"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    entity_type: Mapped[str]            # "document" | "dataset" | "model_artifact" | "checkpoint"
    entity_id: Mapped[uuid.UUID]        # the row this tombstone is cleaning up after
    storage_uri: Mapped[str]            # the exact path/URI core/storage.py would open
    status: Mapped[str]                 # "pending" | "deleting" | "deleted" | "failed"
    attempts: Mapped[int] = mapped_column(default=0)
    last_error: Mapped[str | None]
    created_at: Mapped[datetime]
    updated_at: Mapped[datetime]
```

**Workflow**:

1. **Mark for deletion, not delete.** `DELETE /documents/{id}` (or `/datasets/{id}`, or the internal
   call that retires a `model_versions` row/checkpoint) runs a single DB transaction that (a) sets the
   owning row's status to a terminal "deleted"/soft-deleted state (or removes it outright, per the
   entity's own retention rule in §3.8/§3.6) and (b) inserts a `file_tombstones` row with
   `status="pending"` pointing at its `storage_uri`. **The physical file is not touched in this
   transaction.** This is the step that actually can be atomic — it's a pure DB write.
2. **Record the cleanup operation.** The insert in step 1 *is* the record — there is no separate
   "record that we're going to clean up" step, because the tombstone row itself is that record from the
   moment it exists. This is also what makes the workflow resumable: a tombstone that exists but never
   reached `"deleted"` is, by definition, unfinished work.
3. **Delete the physical file asynchronously.** A `default`-queue (CPU) RQ job,
   `workers/jobs/file_cleanup.py`, dispatched via the same outbox mechanism as §5.7 (so the dispatch
   itself is reliable too — a tombstone row is as much an outbox-eligible event as an experiment launch),
   picks up `pending` tombstones, sets `status="deleting"`, calls `core/storage.py`'s `delete(uri)`, and
   on success sets `status="deleted"`. This runs outside any request/response cycle — deleting a 2GB
   model checkpoint file never blocks the `DELETE` API call that triggered it.
4. **Retries on failure.** On an exception (file locked, transient filesystem error, `STORAGE_ROOT`
   temporarily unmounted), `attempts` increments, `last_error` is recorded, and the job is retried with
   the same backoff policy as §5.9 (RQ `Retry`, CPU-queue schedule: 10s/60s/300s). After exhausting
   retries, `status="failed"` — **not** silently dropped; see step 6.
5. **A reconciliation sweep** (the same mechanism as §5.10, extended to cover tombstones) runs
   periodically and re-enqueues any tombstone that has sat `pending` or `deleting` for longer than a
   heartbeat timeout with no live RQ job behind it — the same "outbox row with nothing dispatched"
   failure mode from §5.7 applies here too, and is closed the same way.
6. **Tracking and operator visibility.** `status="failed"` tombstones are surfaced two ways: (a) counted
   in the `/api/v1/healthz`-adjacent ops endpoint (`GET /api/v1/admin/tombstones?status=failed`, new,
   admin-only, not part of the main UI's navigation — an operational endpoint, not a new screen) so a
   growing backlog of undeletable files is visible rather than silent, and (b) each failure writes an
   `audit_log` row (§3.7) so there's a durable trail of "we tried to delete X and couldn't" independent of
   the tombstone table itself.
7. **Preventing orphaned files and broken references, concretely:**
   - *Orphaned file* (file exists, nothing in Postgres references it) is prevented because the file is
     never deleted-and-forgotten from the DB's perspective — the tombstone *is* the DB's record that a
     deletion was requested, so "the DB doesn't know about this file" never happens; the closest analogue
     would be a tombstone stuck `pending` forever, which the reconciliation sweep (step 5) exists to catch.
   - *Broken DB reference* (a row still points at a `storage_uri` with no file behind it) is prevented
     because the owning row's status already changed to its terminal "deleted" state in step 1's
     transaction, *before* the file is touched — nothing that reads the entity through the normal API
     ever sees a "deleted" row and tries to open its file; only the tombstone-cleanup job itself ever
     looks at a to-be-deleted file's `storage_uri` after step 1 commits.
8. **Applied uniformly**: `DELETE /documents/{id}` (§4.6), `DELETE /datasets/{id}` (§4.4), retiring a
   `model_versions` artifact (adapters and full-weight checkpoints alike — same `entity_type:
   "model_artifact"`/`"checkpoint"` distinction only for operator-facing filtering, not different code
   paths), and the hard-delete account-erasure path (§3.8) all route their actual file removal through
   this one tombstone/cleanup mechanism rather than each inventing its own.
