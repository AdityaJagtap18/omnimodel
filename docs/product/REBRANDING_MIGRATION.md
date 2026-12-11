# OmniModel — Rebranding Migration Checklist

Date: 2026-12-11. Produced by Phase A reconnaissance before any change was made. Every file below was
confirmed by direct grep of the actual repository, not assumed.

## Inventory of "DocuTune" references found

| File | Context | Decision |
|---|---|---|
| `frontend/src/index.html:5` | `<title>DocuTune</title>` | Rename → OmniModel |
| `frontend/src/app/shared/components/sidebar/sidebar.html:4` | Sidebar brand name | Rename → OmniModel |
| `frontend/src/app/features/auth/login/login.html:5,21` | Login brand name + "Sign in to DocuTune" | Rename → OmniModel |
| `frontend/src/app/features/auth/login/login.ts:48` | Demo login email `demo@docutune-test.com` | **Left as-is.** This is a literal credential for a real, already-seeded account in the live database. Renaming it would require also updating the live `users` row's email, which is a live-data change with no product-identity benefit (it's never shown to a user; it's an internal demo credential). Not touched. |
| `frontend/src/app/core/services/deployment.service.ts` | Dead, orphaned mock file (already flagged in `REMAINING_WORK.md` #4) with hardcoded `docutune-*` model names | **Deleted** — zero importers (confirmed by audit), this was already recommended for removal. |
| `backend/app/config.py:9` | Default `DATABASE_URL` connection string (`docutune` user/db/password) | **Left as-is — infra identifier, not product branding.** See "Explicitly out of scope" below. |
| `backend/app/main.py:22-23,100` | Logger names `docutune.outbox`/`docutune.request`; FastAPI `title="DocuTune API"` | Logger names and API title renamed → `omnimodel.*` / "OmniModel API". Logger name changes are cosmetic (Python logging) and carry no external contract. |
| `backend/app/models/platform_settings.py:18` | SQLAlchemy column default `default="DocuTune"` | Renamed → `"OmniModel"`. **The live database row already holds `platform_name = "Acme Docs Platform"`** (set by an earlier admin/test action in this project) — this is live, admin-owned data and was *not* overwritten; only the schema default for brand-new installs changes. |
| `backend/app/services/experiment_service.py:108` | `mlflow_client.start_run(experiment_name="docutune", ...)` | **Renamed in a provenance-preserving way**: the live MLflow experiment (`experiment_id=1`, holding all 12 real historical training runs) was renamed via MLflow's own `experiments/update` API from `"docutune"` → `"omnimodel"`, keeping the same experiment_id and every historical run attached to it. The code literal was then updated to match, so new training runs continue landing in the *same* experiment, not a fresh empty one. |
| `backend/app/ml/measured_vram.json` | Contains the string `docutune` in a file path or provenance note (not re-verified field-by-field) | **Left as-is** — this file is historical measurement provenance (committed evidence from real training runs); rewriting it would alter a primary evidence artifact already cited in the independent verification audit. Any literal product name inside it is incidental documentation, not user-facing branding. |
| `docker-compose.yml` | `POSTGRES_DB/USER/PASSWORD: docutune`, image name `docutune-worker-gpu`, backup filename prefix | **Left as-is — infra identifiers.** See below. |
| `README.md` | Full rewrite needed (stale Phase 2.1 description, old product name throughout) | Rewritten for OmniModel as part of documentation pass. |
| `docs/**` (19 files) | Historical phase reports, architecture docs, the independent verification audit, PRD | **Not retroactively renamed.** See "Historical documents" below. |

## Explicitly out of scope: infrastructure identifiers

The following are internal plumbing, never shown to a user, and renaming them requires destructive or
high-risk infrastructure operations with zero product-identity benefit:

- **Postgres `POSTGRES_DB`/`POSTGRES_USER`/`POSTGRES_PASSWORD` = `docutune`** — renaming the database
  or role name on a live, populated Postgres instance means either a full dump/restore cycle or
  `ALTER DATABASE/ROLE RENAME`, both of which risk the real data this audit spent significant effort
  verifying is genuine (12 real experiments, real documents, real chat history, real audit log). No
  user ever sees this string. **Not renamed.**
- **Docker image name `docutune-worker-gpu`** — a local build tag, invisible to users. **Not renamed.**
- **Backup filename prefix** (`docutune_<timestamp>.dump`) — cosmetic, affects nothing. **Not renamed.**

If a genuine production cutover ever happens, these should be renamed then, as part of a deliberate
infra migration with its own backup/rollback plan — not folded into a UI rebrand.

## Historical documents: not retroactively rewritten

Per this project's own established rule (carried over from the independent verification audit):
**historical point-in-time records are not rewritten to erase their original context.**
`docs/FRONTEND_IMPLEMENTATION_REPORT.md`, `docs/backend/09-implementation-roadmap.md`,
`docs/product/PRODUCT_ACCEPTANCE_MATRIX.md`, `docs/product/INDEPENDENT_VERIFICATION_AUDIT.md`, and
every dated phase report correctly describe what was true about "DocuTune" at the time they were
written. They are left untouched as historical record. New documentation (this file, the PRD,
README, and the six new OmniModel docs this task requires) uses OmniModel throughout and, where it
references a historical document, says so explicitly (e.g. "the Independent Verification Audit,
written under the product's former name DocuTune, found...").

## Live-state changes made during this rebrand (disclosed, not hidden)

1. MLflow experiment `experiment_id=1` renamed `docutune` → `omnimodel` via the real MLflow REST API
   (`POST /api/2.0/mlflow/experiments/update`). Verified post-rename: same `experiment_id`, same
   `creation_time` (1796889522941), new `last_update_time`. All 12 historical runs remain attached.
2. `deployment.service.ts` (dead code) deleted.
3. `platform_settings.platform_name`'s SQLAlchemy *default* changed; the live row's actual value
   (`"Acme Docs Platform"`, set by a prior admin action) was **not** touched — admin-set data is not
   overwritten by a rebrand.

## Scope boundary for this rebrand pass

This checklist covers Part 2 (rebranding) only. Parts 3-11 (model lifecycle reorganization, Evaluation
Lab, metric registry, statistical analysis) are tracked separately — see
`docs/product/OMNIMODEL_PRODUCT_OVERVIEW.md` and `docs/product/OMNIMODEL_EVALUATION_FRAMEWORK.md` for
what was actually built versus deferred, with reasons.
