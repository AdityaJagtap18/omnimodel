# 11. Changelog and Unresolved Technical Decisions

## 11.0 Revision 3 — final architecture corrections (this pass)

Four specific corrections requested in the second review, addressed by updating the existing documents
in place (no new competing architecture):

**A. Hardware verification consistency.** [07-ml-execution-and-hardware.md §7.6](07-ml-execution-and-hardware.md)
is now the single canonical definition of a **five-stage** sequence, replacing the earlier four-stage
numbering that bundled bitsandbytes into Stage 1 and bundled "load a model" with "train" into one
Stage 4: **1** host CUDA/PyTorch verification → **2** BitsAndBytes compatibility verification (a
synthetic 4-bit-layer test, independent of any real model) → **3** model loading and forward-pass
testing (host-level, first real VRAM reading) → **4** GPU visibility inside Docker (visibility only,
explicitly *not* sufficient to call "Docker GPU compatibility verified") → **5** model loading and
training inside the actual `worker-gpu` container (this is the only stage that earns "Docker GPU
compatibility: verified," and only per base-model/method pairing). [08-docker-architecture.md §8.8](08-docker-architecture.md)
now explicitly frames its checklist as the Stage-4 sub-steps, not a separate count, and states that
none of those four sub-steps individually constitutes GPU-compatibility verification.
[09-implementation-roadmap.md](09-implementation-roadmap.md)'s Phase 2.0/2.6/2.7 gates were renumbered
to reference Stages 1–3 / 4 / 5 respectively, matching §7.6 exactly.

**B. Reliable file deletion.** New [05-job-execution-and-state-machine.md §5.12](05-job-execution-and-state-machine.md):
a shared `file_tombstones` table (added to the ER diagram, §3.2) plus a mark-then-async-delete workflow
— the owning row is marked deleted and a tombstone row inserted in one DB transaction (the only part
that *can* be atomic), a CPU-queue job deletes the physical file asynchronously with retries (reusing
§5.9's backoff policy) and a reconciliation sweep (reusing §5.10's mechanism) for stuck tombstones,
failures are tracked via an admin-only `GET /api/v1/admin/tombstones?status=failed` endpoint and an
audit-log entry rather than silently dropped. Applied uniformly to documents, datasets, model artifacts,
and checkpoints (§5.12 point 8). This **corrects** two places in the prior revision that incorrectly
claimed file deletion was "synchronous with the DB transaction committing" —
[03-architecture-and-er-diagram.md §3.8](03-architecture-and-er-diagram.md) and
[10-document-intelligence-and-rag.md §10.8](10-document-intelligence-and-rag.md) — which is not actually
possible (a Postgres transaction cannot atomically delete a filesystem artifact); both are now corrected
to reference §5.12.

**C. RAG retrieval-quality evaluation.** New [10-document-intelligence-and-rag.md §10.9](10-document-intelligence-and-rag.md):
a frozen, version-controlled ~25–30-pair evaluation set (`backend/tests/fixtures/rag_eval_set.jsonl`),
concrete deterministic computations for retrieval precision/recall@k, context relevance, answer
faithfulness (substring/entailment-lite, not an LLM-judge, specifically for reproducibility), citation
correctness, retrieval latency, and end-to-end response latency, a baseline procedure
(`run_rag_eval.py`) whose actual output is committed as `docs/phase-2/rag_eval_baseline.json`, and a
gate added to Phase 2.4b in the roadmap requiring that file to exist with real measured numbers before
Phase 2.9 is allowed to build real chat inference on top of retrieval.

**D. Embedding-model migration.** New [10-document-intelligence-and-rag.md §10.10](10-document-intelligence-and-rag.md):
`embedding_model_id`/dimension tracked per chunk row (already structurally present, now formalized as
the migration mechanism), queries rejected outright on a dimension/model mismatch rather than ever
reaching pgvector's distance operator, old and new embeddings coexist side by side (no deletion before
a new indexing succeeds), a staged re-embedding backfill job, an `active_embedding_model_id` pointer
that flips only after 100% successful backfill, rollback as a single pointer flip (no re-embedding, no
data loss), and cleanup of superseded embeddings only as a deliberate later admin action routed through
§5.12's tombstone workflow.

**E. Refresh-token concurrency.** [06-security-design.md §6.4](06-security-design.md) rewritten from a
flat, unexplained 5-second grace window to a **lock-and-cache** model: `SELECT ... FOR UPDATE` row
locking serializes concurrent requests presenting the same token; the request that wins the lock caches
its exact rotation response on the token row for a short window; any other request that was genuinely
racing for that same rotation receives the identical cached response (legitimate concurrency, including
the explicit multi-tab case, §6.4.6) rather than being treated as reuse; a token presented after its
rotation's cache has expired with no live cache entry is unambiguous reuse and revokes the whole token
family. The distinction between "legitimate concurrency" and "suspicious reuse" is now structural (tied
to whether a request was part of the same in-flight rotation) rather than time-based.

---

## 11.1 List of changes made in Revision 2

Per the review's eight points, in order:

**1. Frontend integration**
- Softened §0 of the integration matrix from "zero interface changes, ever" to "prefer reuse, use a thin
  adapter at the service boundary when shapes genuinely diverge" — added §0.1 naming the three places an
  adapter is actually used (Documents' local interface, experiment/dataset filter label resolution, chat
  citations).
- Added §9 (signal update pattern after an HTTP request — three concrete shapes: read/populate, optimistic
  write, async job-backed write) and §10 (loading/error/retry/polling: shared `loading`/`error` signals,
  a new `dt-error-banner` shared component, manual vs. automatic retry rules, the `pollJob` helper and its
  cleanup via `DestroyRef`) to the integration matrix.

**2. Authentication**
- Security design expanded from 5 sections to 11. Added: credentialed CORS config (§6.2), double-submit
  CSRF cookie + header (§6.3), refresh-token rotation with family-based reuse detection and a 5-second
  race-tolerance grace window (§6.4), logout/revocation scope clarified to "whole token family" (§6.5),
  one-shot (non-polling) session restoration on app boot (§6.6), account deactivation + role-change
  re-validated on every request rather than trusted from a stale JWT claim (§6.7).

**3. Database and ownership**
- Architecture doc gained §3.5 (explicit ownership table per entity, admin-vs-user access summarized),
  §3.6 (every FK's `ON DELETE` behavior justified individually, unique constraints, indexes tied to
  actual query patterns), §3.7 (single append-only `audit_log` table, not per-table history), §3.8
  (soft-delete for users, explicit hard-delete path with its own constraints, MLflow/model-version
  records are never user-deletable), §3.9 (reproducibility fields — see point 7 below, same change).
  *(§3.8's claim at the time that dataset/document file deletion was "synchronous with the DB
  transaction" was incorrect as stated — a filesystem delete cannot join a Postgres transaction — and
  was corrected in Revision 3, §11.0.B above, to the tombstone/outbox design.)*

**4. Reliable background execution**
- Job-execution doc gained §5.7 (transactional outbox: entity write + outbox row in one transaction, a
  poll-and-dispatch loop, so a crash between DB commit and `queue.enqueue` can no longer strand a
  `queued` row with nothing behind it), §5.8 (RQ-job-id-as-idempotency-key dedup, re-check-status-first
  job bodies, upload-hash duplicate detection), §5.9 (transient-vs-permanent failure distinction; RQ
  `Retry` for CPU jobs, a narrow custom retry for a specific recognized set of transient CUDA errors on
  GPU jobs, no blind retry of deterministic failures), §5.10 (heartbeat columns, a reconciliation sweep
  on worker startup and on a timer, worker-crash → cleanly `failed` not stuck `running`), §5.11 (expanded
  cancellation: `queued` cancels immediately via `job.cancel()`, `running` cancels cooperatively at the
  next checkpoint with a `cancelRequested` flag the worker alone clears by writing the terminal status).

**5. Document intelligence and RAG**
- New document, [10-document-intelligence-and-rag.md](10-document-intelligence-and-rag.md): parsing
  (format dispatch, `needs_ocr` flag for scanned PDFs, no OCR implementation yet), chunking (fixed-size +
  overlap, sentence-snapped, page numbers retained for citations), an embedding model registry mirroring
  the adaptation-method registry pattern, a `VectorStore` interface with pgvector as the sole initial
  implementation (justified against a dedicated vector DB at this corpus scale), retrieval with
  **mandatory, structurally-enforced** owner-id filtering (denormalized onto `document_chunks` so the
  filter can never be accidentally omitted), deterministic (not model-self-reported) citations attached
  to `ChatMessage` via the adapter pattern from point 1, and a reprocessing/deletion story consistent with
  §3.8's retention rules.

**6. GPU and hardware validation**
- ML/hardware doc restructured around an explicit "every VRAM figure is provisional until measured"
  framing (§7.5) and a **four-stage verification sequence** (§7.6): host-level compatibility (Stage 1),
  GPU-visible-inside-Docker (Stage 2), small-model-load smoke test (Stage 3), small-training smoke test
  with measured peak VRAM (Stage 4) — a method/model pairing is only offered without a caveat after
  Stage 4 passes *for that exact pairing*. Added a configurable `VRAM_SAFETY_MARGIN_GB` (§7.7) and an
  additive `ResourceEstimate.basis: 'measured' | 'estimated'` field surfaced via the existing `notes`
  array, no new UI (§7.8). Docker doc gained the matching GPU-passthrough verification checklist (§8.8),
  WSL2-specific prerequisites (§8.6) vs. native-Linux prerequisites (§8.7), since this machine is Windows.

**7. Model and experiment reproducibility**
- Addressed together with point 3: §3.9 pins `base_model_revision` (exact revision/hash, not a mutable
  "latest" tag), `dataset_version_id` (the *specific* version trained on, fixed at launch time, no longer
  silently following "the dataset's current version" if a new version is uploaded later), the full
  `hyperparameters` object, `seed`, `eval_config`, and `mlflow_run_id` — on both `experiments` and a new
  `comparisons` table for base-vs-trained inference runs, so either kind of result can be reconstructed
  from stored fields alone.

**8. Docker and deployment**
- Docker doc gained §8.6 (Windows/WSL2-specific prerequisites — Docker Desktop's own GPU support path,
  not a manual NVIDIA Container Toolkit install), §8.7 (native Linux prerequisites, for completeness, so
  the Compose design isn't silently Windows-only), §8.8 (four-step GPU passthrough verification
  checklist), §8.9 (per-volume backup strategy: `pg_dump` for Postgres, file-level backup for
  `artifact_storage`, explicitly **no** backup for Redis since the outbox design in point 4 makes
  Postgres the sole durable record), §8.10 (real health-check-gated `depends_on`, replacing the original
  doc's bare dependency list, plus a new unauthenticated `/api/v1/healthz` that actually checks DB/Redis
  connectivity rather than just reporting "the process started").
- Roadmap (§9) rewritten to interleave all of the above at the phase where it actually belongs (outbox/
  idempotency in 2.4, RAG in a new 2.4b, full auth scope in 2.2, Hardware Stages 1–4 split across 2.0/
  2.6/2.7, reproducibility and cancellation in 2.7, backup drills in 2.1 and 2.10) rather than appending
  a ninth "do the review items" phase at the end.

## 11.2 Unresolved technical decisions

These need a decision from you before (or early in) implementation — none of them blocks *starting*
Phase 2.0/2.1, but each is called out so it isn't silently decided by whoever writes the code first:

1. **Preference-pair dataset schema for DPO/ORPO.** Flagged in [07 §7.1](07-ml-execution-and-hardware.md)
   as a reason those objectives stay unimplemented — `DatasetInfo`'s current `instruction/input/output`
   row shape has no natural "chosen vs. rejected" pair. Needs a decision on whether to extend
   `DatasetInfo` (a new, documented interface change, per the brief's approval requirement) or introduce
   a parallel preference-dataset type, whenever DPO/ORPO is actually prioritized. Not needed for Phase
   2.0–2.10 above.
2. **Vector store choice beyond Phase 2.** §10.5 picks pgvector for the initial cut and explicitly
   designs a swappable interface; if document volume per user is expected to grow far beyond "a handful
   of PDFs" sooner than later, it may be worth deciding the second `VectorStore` implementation's target
   now rather than letting it be an unplanned migration later. No action needed unless that growth is
   anticipated soon.
3. **Embedding model size/quality trade-off** — *partially resolved in Revision 3*: §10.9 now adds a
   concrete evaluation gate (precision/recall/faithfulness/citation-correctness against a frozen eval
   set) rather than leaving quality unmeasured. What's still open: the **pass/fail threshold** for each
   metric is deliberately left unset until the first real baseline run produces actual numbers (§10.9's
   last paragraph) — someone needs to decide, once that first run exists, whether its numbers are
   "good enough to ship" or whether the embedding model/chunking parameters need another iteration
   first. Not a decision that can be made before the data exists.
4. **VRAM safety margin's actual value.** §7.7 ships `1.5GB` as a starting default explicitly pending
   real variance data from Stage 5 runs (§7.6 — renumbered from "Stage 4" in Revision 3's hardware-
   consistency fix). This should be revisited once a handful of real training runs exist (end of Phase
   2.7/2.8), not treated as final now.
5. **OCR for scanned documents.** Explicitly out of scope for Phase 2.4b (§10.2) — flagged `needs_ocr`
   rather than processed. Worth a decision on priority (Tesseract integration vs. accepting the gap)
   once real documents are tested against the pipeline.
6. **Rate-limit thresholds** (§6.11, carried over from the original doc, unchanged): the `30/min` figure
   on chat/comparison endpoints is a placeholder, not derived from expected real usage; worth revisiting
   once there's a sense of actual concurrent-user load.
7. **Backup schedule and retention window** (§8.9): "daily" is proposed without a stated retention
   policy (how many daily backups to keep, where "outside the Docker volume" concretely means on this
   specific machine — an external drive, a NAS, a cloud target). This is an operational decision tied to
   what hardware/storage you actually have available for backups, not something this document can decide
   on its own.
8. **New in Revision 3 — rotation-response-cache window duration** (§6.4.3): 10 seconds is proposed as
   "generous relative to realistic latency," not measured against this deployment's actual network/DB
   round-trip times. Low-stakes to get slightly wrong (too short risks an occasional false "reuse" on a
   slow connection; too long slightly widens — without weakening the core guarantee, per §6.4.4 — the
   window in which a replayed request would be treated as concurrency) but worth a deliberate value once
   real latency data exists rather than staying at the placeholder.
9. **New in Revision 3 — superseded-embedding retention period** (§10.10 step 6): old embeddings are
   kept until a deliberate later admin action deletes them, with no proposed default retention period.
   Needs a decision on how long to keep a superseded embedding model's chunks around "just in case" of
   rollback before treating the migration as final and reclaiming the storage.
10. **New in Revision 3 — tombstone admin-visibility endpoint's place in the product.** §5.12 point 6
    adds `GET /api/v1/admin/tombstones?status=failed` as an operational endpoint with no UI. Worth a
    decision on whether a failed-cleanup backlog ever needs to surface in the actual Settings screen
    (admin-visible operational health) or stays purely an ops/on-call concern reached outside the product.

## 11.3 Final implementation sequence (pointer)

The full phase-by-phase sequence with dependencies and testing gates is
[09-implementation-roadmap.md](09-implementation-roadmap.md) (revised in this pass — see its dependency
diagram at the end). Summary of the order: **2.0 → 2.1 → 2.2 → 2.3 → 2.4 → {2.4b, 2.5} → 2.6 → 2.7 → {2.8,
2.9} → 2.10**, with 2.6 depending on both 2.0 and 2.4, and 2.9 depending on both 2.7 and 2.4b.
