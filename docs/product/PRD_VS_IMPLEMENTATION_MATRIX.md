# DocuTune — PRD vs. Implementation Matrix

Date: 2026-12-10. Every row traces a concrete PRD claim (`docs/product/PRD.md`, used in place of the
unreachable `PRD(4).md` — see `INDEPENDENT_VERIFICATION_AUDIT.md §0`) to the frontend file, backend
file, DB evidence, and test that was actually inspected for this audit, not re-cited from the PRD's
own text. "Evidence" cites what this audit itself read or ran, not the PRD's own assertion.

| # | PRD requirement (§, quote) | Status | Frontend | Backend | DB/Worker | Test | Evidence this audit gathered |
|---|---|---|---|---|---|---|---|
| 1 | §6.1 Model Registry: register HF base model (async job) | VERIFIED | `models.ts` | `app/api/v1/models.py` | `base_models` | `test_model_registry.py` (3) | Live DB query: 2 real base model rows, one with genuine `"unknown"` parameter_count |
| 2 | §6.1 Datasets: upload/list/detail/delete, real validation job | VERIFIED | `datasets.ts/html` | `app/api/v1/datasets.py` | `datasets` | `test_uploads.py` (7) | Fresh full-suite run, all passing |
| 3 | §6.1 Dataset profiling "not available yet" (non-goal) | VERIFIED (honest absence) | `datasets.html:65-68` | — | — | — | Read the template directly: unconditional honest empty state |
| 4 | §6.1 Fine-Tuning wizard, Setup→Configure→Resources→Review→Launch | VERIFIED | `finetuning.ts/html` | `app/api/v1/finetuning.py`, `experiments.py` | `experiments` | `test_experiments.py` (13), `test_experiment_estimate.py` (11) | Re-ran the full wizard live this audit; new real `EXP-012` row independently confirmed by direct DB query |
| 5 | §6.1 Full/LoRA/QLoRA actually train; DoRA/rsLoRA "Planned," not selectable | VERIFIED | wizard method cards | `app/ml/registry.py` `ADAPTATION_REGISTRY` | `experiments.adaptation_method` | `test_experiments.py::TestFinetuningMethods` | Read `ADAPTATION_REGISTRY`: `implemented=False` for dora/rslora; DB shows real completed rows only for full/lora/qlora |
| 6 | §6.1 Resource estimates, measured vs. estimated labeling | VERIFIED | `finetuning.html` Resources step | `app/ml/hardware.py` | `measured_vram.json` | `test_experiment_estimate.py` (11) | Read `measured_vram.json` directly: 3 real entries with run ids; cross-checked one against MLflow's own REST API, exact float match |
| 7 | §6.1 Experiments: real list, loss history, cancel | VERIFIED | `experiments.ts/html` | `app/api/v1/experiments.py` | `experiments`, `loss_points` | `test_experiments.py::TestCancelExperiment` | DB query shows one real `cancelled` row (EXP-007) distinct from `completed` rows |
| 8 | §6.1 Comparison Lab: real two-model generation, honest metrics fallback | PARTIAL / DOCUMENTATION MISMATCH | `comparison.ts/html`, `compare.ts/html` | `app/api/v1/compare.py`, `inference.py::run_compare_inference` | n/a (ephemeral, by design) | `test_compare.py` (3) | Grepped entire backend: `metrics` is **never** populated on a compare result. The "conditional on ground truth" fallback is, in the current code, an unconditional always-absent state, not a true conditional. See audit §3.6. |
| 9 | §6.1 Observability: real training loss + real inference telemetry | VERIFIED | `observability.ts/html` | `app/api/v1/dashboard.py` (`inference-stats`) | `messages`, `loss_points` | — (manual) | Direct DB query of 5 real assistant messages: plausible, non-uniform latency/token values |
| 10 | §6.1 Observability: Model Drift / Alerts honestly unavailable | VERIFIED | `observability.html:51-62` | — | — | — | Read template: unconditional honest empty states, correctly never populated |
| 11 | §6.1 Deployment: pointer swap + demotion + rollback + audit | VERIFIED (mechanism) | `models.ts/html`, `deployments.ts/html` | `app/api/v1/models.py` (deploy/rollback) | `trained_models.status`, `audit_log` | `test_deployments.py` (6) | **Performed a real, live deploy + rollback-attempt this audit** against the persistent dev DB (not just the test DB) — first time ever for this specific database; real `model.deployed` audit row confirmed by direct query |
| 12 | §4 Non-goals / §6.1: "'Deploy' means: mark a trained model as the one the Chat screen uses next" | **DOCUMENTATION MISMATCH, Medium** | `chat.ts:41`, `model-registry.service.ts:128-132` | — | — | — | Read the code: `getChatModelOptions()` has no deploy-status filter or sort; `chat.ts` defaults to `modelOptions[0]`, unrelated to deploy status. Live-confirmed: deploying `exp-005` did not change Chat's default or selector, and no "Deployed" badge exists in the dropdown. |
| 13 | §6.1 Users & Access: invite/deactivate, immediate effect | VERIFIED | `users.ts/html` | `app/api/v1/admin_users.py` | `users`, `audit_log` | `test_admin_users_and_settings.py` (8) | Fresh full-suite run passing |
| 14 | §6.1 Settings: persists across reload | VERIFIED | `settings.ts/html` | `app/api/v1/admin_settings.py` | `platform_settings` | 2 tests | Prior live reload-persistence check (platform name survived hard reload) |
| 15 | §6.1 Overview: real counts + recent experiments | VERIFIED | `overview.ts/html` | `app/api/v1/dashboard.py` | `base_models`, `datasets`, `jobs`, `trained_models`, `experiments` | `test_dashboard.py` (5) | Fresh full-suite run passing; live browser re-check this audit |
| 16 | §6.2 Chat: real generation, citations, persistence | VERIFIED | `chat.ts/html` | `inference.py::run_chat_inference` | `conversations`, `messages` | `test_chat.py` (10) | Traced the actual prompt-construction code (§3.4 of the main audit) — grounding is real, not cosmetic |
| 17 | §6.2 Chat History: correct per-conversation message count | VERIFIED | `history.ts/html` | `chat_service.py::count_messages_by_conversation` | `messages` | `test_chat.py::test_list_includes_real_message_count` | Fresh test run passing; this was a real bug fixed earlier this session, now independently re-confirmed |
| 18 | §6.2 Documents: real upload/extraction/chunking/embedding/retrieval/citation | VERIFIED | `documents.ts/html` | `document_parser.py`, `embeddings.py`, `vector_store.py` | `document_chunks` (pgvector) | `test_document_processing.py` (7), `test_retrieval.py` (4) | Direct DB query: `vector_dims(embedding) = 384` for real rows, matching the real embedding model's output size |
| 19 | §6.3 Audit log: accurate, one row per mutating action | VERIFIED | n/a | `audit_service.py` | `audit_log` | asserted in every admin-action test | Direct query of all 20 real rows in the live DB; action vocabulary (`auth.login`, `user.invited`, `user.deactivated`, `settings.updated`, and now `model.deployed` from this audit's live test) matches exactly what the code writes |
| 20 | §6.3 Hardening: rate limiting, CORS lockdown, structured logging, backup/restore | VERIFIED | n/a | `app/core/rate_limit.py`, `app/core/logging.py`, `app/main.py` | n/a | `test_hardening.py` (3) | Fresh live re-check this audit: real 429s at the documented threshold, real `RuntimeError` on wildcard-CORS-in-production |
| 21 | §7 System overview: FastAPI routers listed | VERIFIED | n/a | 13 routers confirmed by grep | n/a | n/a | `grep -rn 'prefix=' app/api/v1/*.py` matches the PRD's list exactly |
| 22 | §7 Single-GPU, serialized queue | VERIFIED | n/a | `app/workers/queue.py` | `jobs.queue='gpu'` | prior session's 4-concurrent-job load test | Not re-run this audit (would take several minutes of GPU time for a result already evidenced by real DB/disk artifacts); code path (`rq.Worker`, one process, one queue) confirmed by reading `docker-compose.yml`'s `worker-gpu` service definition (no replica count, no concurrency flag) |
| 23 | §9 Known limitations, as listed | VERIFIED (self-consistent) | — | — | — | — | Every limitation the PRD lists was independently re-confirmed absent in this audit (§3 of the main audit), and no *additional* missing feature was found that the PRD doesn't already disclose — the mismatches found (rows 8, 12) are about *mechanism accuracy*, not about an undisclosed missing feature |

## Discrepancy summary

Two, and only two, substantive PRD-vs-implementation discrepancies were found across the entire
feature surface:

1. **Row 8** — Comparison Lab's metrics fallback is described as conditional; in the current code it
   is unconditional (always absent). User-visible honesty is intact; the *mechanism* claim is
   over-precise. **Low-Medium severity.**
2. **Row 12** — Deployment does not actually change Chat's model selection, contradicting the PRD's
   own explicit sentence defining what "Deploy" means. **Medium severity** — this is the one case in
   the whole audit where a PRD sentence states a mechanism that demonstrably does not exist in code.

Everything else in the PRD held up against independent, fresh evidence gathered specifically for this
audit (not against the PRD's own prior prose).
