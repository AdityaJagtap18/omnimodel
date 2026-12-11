# VPS Deployment

OmniModel deployed to a non-GPU VPS at `187.127.108.141`, behind two subdomains:

- `https://omnimodel.adityajagtap.com` — frontend (Angular, served by nginx inside the container)
- `https://omnimodel-api.adityajagtap.com` — backend API (FastAPI)

Two origins, not one, because the frontend calls the API from the browser and the API's own
`/api/v1` routes would otherwise collide with the frontend's own paths on one origin. See
[`../../VPS_DEPLOYMENT_PLAYBOOK.md`](../../../VPS_DEPLOYMENT_PLAYBOOK.md) (the generic checklist
this deployment follows) for why.

## What's different from local

This VPS has **no GPU**. `docker-compose.prod.yml` omits the `worker-gpu` service entirely (it
requests an `nvidia` device in local `docker-compose.yml`, which fails to schedule without one).
Consequences:

- **Works here**: frontend, API, admin/model-registry/comparison-history pages, document
  ingestion and RAG chat (`worker-cpu-inference` runs the same image as `worker-gpu` but with no
  GPU device reservation and `CUDA_VISIBLE_DEVICES=""` — real CPU-backed inference, just slower),
  document-processing/embedding jobs (`worker-cpu`, the "default" queue, always CPU-only).
- **Does not work here**: fine-tuning (full/LoRA/QLoRA) and the Evaluation Lab's Benchmark
  Evaluation runs. Both dispatch to the `"gpu"` RQ queue, which no worker here serves — a run
  created on this deployment stays `queued` forever rather than failing loudly. Do that work on a
  machine with a real GPU (see the main README's "Backend API" / "Docker Compose" sections) and
  treat this VPS as the always-on, lighter-weight deployment.

## One-time VPS setup

Followed the generic playbook's steps 1–5 exactly:

1. DNS: `A` records for both subdomains → `187.127.108.141`.
2. A dedicated `ed25519` deploy keypair (not reused from any personal key), its public half added
   to the VPS's authorized keys.
3. Checked for a pre-existing nginx/other services on ports 80/443 before choosing a proxy
   strategy.
4. Installed Docker + the compose plugin.
5. One nginx vhost per subdomain, each proxying to a **loopback-only** container port (never
   `0.0.0.0` — nginx is the one public entry point), then `certbot --nginx` for both.

## Images and CI/CD

`docker-compose.prod.yml` names `ghcr.io/adityajagtap18/omnimodel-<service>:latest` for `api`,
`worker-cpu`, `mlflow`, and `frontend` — built and pushed by `.github/workflows/deploy.yml` on
every push to `main`, then pulled (never built) on the VPS. `worker-cpu-inference` is the one
exception: it builds from `Dockerfile.worker-gpu`, the same multi-GB CUDA/torch image the GPU
worker uses, which doesn't build reliably on a free GitHub Actions runner — it's built once,
directly on the VPS, and only rebuilt there manually, not on every push.

Real secrets (`backend/.env.prod`) live on the VPS only — see
[`../../backend/.env.prod.example`](../../backend/.env.prod.example) for the shape. CI/CD needs
these repo secrets (**Settings → Secrets and variables → Actions**): `VPS_HOST`, `VPS_USER`,
`VPS_SSH_KEY`, `VPS_PORT`, `VPS_DEPLOY_PATH`.
