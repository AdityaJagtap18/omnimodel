# 8. Docker Compose Architecture

## 8.1 Services

```yaml
services:
  postgres:
    image: postgres:16
    volumes: [pg_data:/var/lib/postgresql/data]
    environment: [POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD]
    healthcheck: pg_isready

  redis:
    image: redis:7
    volumes: [redis_data:/data]
    healthcheck: redis-cli ping

  api:
    build: { context: ./backend, dockerfile: Dockerfile.api }   # CPU-only image, no torch
    depends_on: [postgres, redis]
    environment: [DATABASE_URL, REDIS_URL, JWT_SECRET, MLFLOW_TRACKING_URI, STORAGE_ROOT, CORS_ORIGINS]
    volumes: [artifact_storage:/data/storage]
    ports: ["8000:8000"]
    command: alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000

  worker-cpu:
    build: { context: ./backend, dockerfile: Dockerfile.worker-cpu }
    depends_on: [postgres, redis]
    environment: [DATABASE_URL, REDIS_URL, MLFLOW_TRACKING_URI, STORAGE_ROOT]
    volumes: [artifact_storage:/data/storage]
    command: rq worker default
    deploy: { replicas: 2 }    # safe to scale; CPU-only, stateless jobs

  worker-gpu:
    build: { context: ./backend, dockerfile: Dockerfile.worker-gpu }   # CUDA base image + torch/transformers/peft/trl/bitsandbytes
    depends_on: [postgres, redis, mlflow]
    environment: [DATABASE_URL, REDIS_URL, MLFLOW_TRACKING_URI, STORAGE_ROOT, HF_TOKEN]
    volumes: [artifact_storage:/data/storage]
    command: rq worker gpu
    deploy:
      replicas: 1              # exactly one physical GPU
      resources:
        reservations:
          devices: [{ driver: nvidia, count: 1, capabilities: [gpu] }]

  mlflow:
    build: { context: ./backend, dockerfile: Dockerfile.mlflow }   # lightweight: mlflow server only
    depends_on: [postgres]
    environment: [MLFLOW_BACKEND_STORE_URI, MLFLOW_ARTIFACT_ROOT]
    volumes: [artifact_storage:/data/storage]
    ports: ["5000:5000"]

  frontend:
    build: { context: ./frontend }     # unchanged Angular app, served via nginx or `ng serve` in dev
    ports: ["4200:80"]
    depends_on: [api]

volumes:
  pg_data:
  redis_data:
  artifact_storage:
```

## 8.2 GPU passthrough

- Requires the NVIDIA Container Toolkit installed on the Windows/WSL2 Docker Desktop host (or native
  Linux Docker host). `worker-gpu`'s `deploy.resources.reservations.devices` block is the Compose v2 way
  to request GPU passthrough; the equivalent `docker run --gpus all` flag if invoked outside Compose.
- `Dockerfile.worker-gpu` bases off an official CUDA runtime image matching the CUDA version validated in
  [07-ml-execution-and-hardware.md §7.5](07-ml-execution-and-hardware.md) (12.8+), not a generic
  `python:3.x` image — the kernel compatibility risk discussed there is a base-image concern as much as a
  pip-version concern.
- `api` and `worker-cpu` never request a GPU device and never install `torch`/`bitsandbytes` — enforced by
  using a separate `requirements-gpu.txt` only referenced in `Dockerfile.worker-gpu`, so an accidental
  `import torch` in API code fails immediately in CI rather than silently working locally and breaking in
  a minimal deploy.

## 8.3 Volumes

- `pg_data`, `redis_data` — standard named volumes, not bind mounts, so they survive `docker compose down`
  (without `-v`) and aren't accidentally committed to the repo.
- `artifact_storage` — the one volume shared by `api`, `worker-cpu`, `worker-gpu`, and `mlflow`, backing
  the `STORAGE_ROOT` filesystem layout from
  [05-job-execution-and-state-machine.md §5.5](05-job-execution-and-state-machine.md). All four services
  mount it at the same path (`/data/storage`) so a path stored in the DB (`storage_path`) is valid from
  any of them.

## 8.4 Local dev vs. "prod-like" compose

Two compose files, as is conventional:
- `docker-compose.yml` — the above, used for local development exactly as the brief asks ("local dev /
  Docker Compose setup"). `api` and `frontend` run with hot-reload (`uvicorn --reload`, `ng serve`)
  bind-mounted to the source tree rather than baked into the image, so edits are picked up without a
  rebuild.
- `docker-compose.test.yml` — overrides `postgres`/`redis` to ephemeral/tmpfs-backed instances for the
  integration test suite ([09-implementation-roadmap.md](09-implementation-roadmap.md)'s testing gates),
  no GPU service at all (ML integration tests either mock the worker or are marked to skip when no GPU is
  present, so CI without a GPU runner still exercises everything else).

## 8.5 What stays outside Docker

The NVIDIA driver itself is a host-level install, never containerized. `nvidia-smi` on the host is the
first sanity check before `docker compose up` is even attempted for `worker-gpu` — if the host can't see
the GPU, no container will either.

## 8.6 Windows/WSL2 prerequisites (this development machine)

Docker Desktop on Windows runs containers inside a WSL2 Linux VM; GPU passthrough to that VM has its own
prerequisites, distinct from a native Linux Docker host's:

1. Windows 11 (already the case here) with a WSL2-compatible NVIDIA driver installed **on Windows**
   (not inside WSL2 — the Windows driver exposes the GPU to WSL2 automatically; installing a separate
   Linux NVIDIA driver inside the WSL2 distro is unnecessary and can actively conflict).
2. WSL2 itself up to date (`wsl --update`), and Docker Desktop configured to use the WSL2 backend
   (Settings → General → "Use the WSL 2 based engine"), with the WSL integration enabled for whichever
   distro Docker Desktop uses.
3. NVIDIA Container Toolkit is handled by Docker Desktop's own GPU support on Windows+WSL2 — there is no
   separate `nvidia-docker2`/toolkit package to install manually in this specific setup (that manual
   install path is for native Linux hosts, §8.7 below); Docker Desktop's "Use NVIDIA GPU" support,
   enabled automatically when a compatible driver is detected, is what `deploy.resources.reservations.
   devices` (§8.2) relies on here.
4. Verify with `docker run --rm --gpus all nvidia/cuda:12.8.0-base-ubuntu22.04 nvidia-smi` **before**
   attempting `docker compose up worker-gpu` for the first time — this isolates "does Docker Desktop's
   GPU passthrough work at all" from "does our specific worker-gpu image work," matching the same
   isolate-the-failure-surface principle as the Stage 1/Stage 2 split in
   [07-ml-execution-and-hardware.md §7.6](07-ml-execution-and-hardware.md).

## 8.7 Native Linux host prerequisites (if ever deployed off this Windows machine)

For completeness, since the brief's Compose file should not silently assume Windows forever:

1. NVIDIA driver installed on the Linux host.
2. **NVIDIA Container Toolkit** installed explicitly (`nvidia-container-toolkit` package) and
   `sudo nvidia-ctk runtime configure --runtime=docker` run once, followed by a Docker daemon restart —
   this is the step Docker Desktop on Windows does automatically (§8.6) but a bare Linux + Docker Engine
   install does not.
3. Same verification command as §8.6 step 4 applies identically on Linux.

## 8.8 GPU passthrough verification checklist (maps onto Stage 4 of the canonical sequence)

> **Revision note (post-review, consistency fix):** this checklist is the Docker-specific expansion of
> **Stage 4 — GPU visibility inside Docker**, as canonically defined in
> [07-ml-execution-and-hardware.md §7.6](07-ml-execution-and-hardware.md). It is not a separate stage
> count of its own; the four items below are sub-steps that together constitute Stage 4, inserted one
> level finer because they're as much a Compose/Dockerfile concern as an ML one. **None of these four
> steps, individually or together, constitutes "Docker GPU compatibility verified"** — that claim is
> only earned once Stage 5 (model load + training, actually inside `worker-gpu`) also passes; this
> checklist proves visibility, nothing more.

Run in this order on any new machine:

1. `nvidia-smi` on the host — confirms the driver itself works (this duplicates Stage 1's first check;
   it's repeated here because it's the correct starting point if *only* Docker is being debugged, e.g.
   on a machine where Stage 1–3 already passed previously and only the container is now being set up).
2. `docker run --rm --gpus all nvidia/cuda:<matching-version>-base-ubuntu22.04 nvidia-smi` — confirms
   Docker can pass the GPU through at all, independent of this project's images.
3. `docker compose run --rm worker-gpu nvidia-smi` — confirms *this project's* image and Compose
   service definition correctly request and receive the device (catches a misconfigured `deploy` block
   even when step 2 passes).
4. `docker compose run --rm worker-gpu python -c "import torch; print(torch.cuda.is_available())"` —
   confirms the installed PyTorch build inside the image actually sees CUDA (catches a CPU-only wheel
   accidentally baked into `Dockerfile.worker-gpu`, which would pass steps 1–3 and still fail here).

If any of these four sub-steps fails, Stage 4 is **FAIL**, reported as such (actual error message
included), and Stage 5 is **BLOCKED** — never silently skip to a CPU-only container and report GPU
validation as passed; see
[docs/phase-2/PHASE_2_0_HARDWARE_VALIDATION_REPORT.md](../phase-2/PHASE_2_0_HARDWARE_VALIDATION_REPORT.md)
for the explicit status vocabulary used to record this.

## 8.9 Persistent storage and backup strategy

| Volume | Contains | Backup approach |
|---|---|---|
| `pg_data` | All relational data: users, experiments, datasets metadata, conversations, audit log, `document_chunks` vectors (§10.5) | `pg_dump` on a schedule (daily, via a small `backup` one-shot Compose service or a host cron job invoking `docker compose exec postgres pg_dump`), output rotated and kept outside the Docker volume itself (a host directory or external storage) — a backup that lives only inside the volume it's backing up isn't a backup. |
| `artifact_storage` | Dataset files, document uploads, model adapter/full weights, MLflow artifacts | File-level backup (e.g. `rsync`/`robocopy` to external storage) on the same schedule as the DB dump, ideally *paired* — a DB backup without the matching artifact files is missing the weights those rows reference, and vice versa. Taken with writes briefly paused or via a filesystem-consistent snapshot if the backup tool supports it, to avoid capturing a half-written upload. |
| `redis_data` | Queue state only — **not backed up**. Redis here is a job queue and rate-limit counter store, not a system of record; the transactional-outbox design in [05-job-execution-and-state-machine.md §5.7](05-job-execution-and-state-machine.md) specifically ensures Postgres, not Redis, is the durable record of "what work was requested," so losing Redis loses in-flight job scheduling state (recoverable via the reconciliation sweep, §5.10) but never loses data. |

Restore drill (documented, not automated in Phase 2): stop the stack, restore the `pg_dump` into a fresh
`pg_data` volume, restore `artifact_storage` files, `docker compose up`, run the Stage-1-style health
checks (§8.10) before considering the restore complete.

## 8.10 Health checks and startup dependencies

Expanding §8.1's bare `depends_on` lists with actual health-gated startup ordering, since Compose's
`depends_on` alone only waits for a container to *start*, not to be *ready*:

```yaml
  postgres:
    healthcheck: { test: ["CMD", "pg_isready", "-U", "docutune"], interval: 5s, timeout: 3s, retries: 10 }

  redis:
    healthcheck: { test: ["CMD", "redis-cli", "ping"], interval: 5s, timeout: 3s, retries: 10 }

  api:
    depends_on:
      postgres: { condition: service_healthy }
      redis: { condition: service_healthy }
    healthcheck: { test: ["CMD", "curl", "-f", "http://localhost:8000/api/v1/healthz"], interval: 10s, timeout: 3s, retries: 5, start_period: 15s }

  worker-cpu:
    depends_on:
      postgres: { condition: service_healthy }
      redis: { condition: service_healthy }

  mlflow:
    depends_on:
      postgres: { condition: service_healthy }
    healthcheck: { test: ["CMD", "curl", "-f", "http://localhost:5000/health"], interval: 10s, timeout: 3s, retries: 5, start_period: 15s }

  worker-gpu:
    depends_on:
      postgres: { condition: service_healthy }
      redis: { condition: service_healthy }
      mlflow: { condition: service_healthy }

  frontend:
    depends_on:
      api: { condition: service_healthy }
```

`GET /api/v1/healthz` (new, unauthenticated, minimal) checks DB connectivity and Redis connectivity
itself (not just "the process is up") so `api`'s own healthcheck — which `frontend` and both workers
transitively wait on — actually reflects whether the API can do its job, not just whether `uvicorn`
bound a port.
