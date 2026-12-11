# DocuTune — Phase 2 Backend Integration: Audit & Architecture (Revision 3)

**Status: STOP — audit and architecture only. No backend code has been written yet.**

Revision 3 addresses four final architecture corrections (hardware verification consistency, reliable
file deletion, RAG evaluation gate, embedding-model migration, refresh-token concurrency — five items,
grouped as four correction areas A–E in the review) on top of Revision 2's eight review-point response.
All corrections were made by **updating the existing documents in place** — see
[11-changelog-and-open-decisions.md §11.0](11-changelog-and-open-decisions.md) for the exact Revision-3
changelog, §11.1 for Revision 2's, and §11.2 for the full, updated list of unresolved decisions.

Per the non-negotiable requirement: **the existing Angular frontend (`frontend/`) is not touched by this
phase.** Nothing in `frontend/src` has been modified while producing these documents.

**Phase 2.0 has now actually been executed** against the real development machine (not just specified) —
see [docs/phase-2/PHASE_2_0_HARDWARE_VALIDATION_REPORT.md](../phase-2/PHASE_2_0_HARDWARE_VALIDATION_REPORT.md)
for the real commands run, real results, and explicit PASS/FAIL/BLOCKED/NOT TESTED status per check. No
FastAPI code, database migration, or training infrastructure has been implemented — Phase 2.0 is
validation only, per the stop condition.

## Documents in this set

| # | File | Covers |
|---|---|---|
| 1 | [01-repository-audit.md](01-repository-audit.md) | Everything that actually exists in `frontend/` today. |
| 2 | [02-integration-matrix.md](02-integration-matrix.md) | Per-service endpoint mapping, the adapter-vs-reuse rule, signal-update patterns, loading/error/retry/polling behaviour. |
| 3 | [03-architecture-and-er-diagram.md](03-architecture-and-er-diagram.md) | Folder structure, ER diagram (now including `file_tombstones`), ownership, FK/cascade behaviour, constraints/indexes, audit log, deletion & retention (**corrected in Rev. 3** to point at the tombstone workflow instead of a same-transaction file delete), reproducibility fields. |
| 4 | [04-api-specification.md](04-api-specification.md) | Every REST endpoint: method, path, schema, auth, sync/async. |
| 5 | [05-job-execution-and-state-machine.md](05-job-execution-and-state-machine.md) | Outbox, idempotency, retry/backoff, stale-job recovery, cancellation — **plus new in Rev. 3: §5.12, the file-tombstone cleanup workflow** (documents, datasets, model artifacts, checkpoints). |
| 6 | [06-security-design.md](06-security-design.md) | Auth/JWT, CORS, CSRF, session restoration, deactivation — **§6.4 rewritten in Rev. 3** from a flat grace window to a lock-and-cache concurrency model with a stated security rationale. |
| 7 | [07-ml-execution-and-hardware.md](07-ml-execution-and-hardware.md) | Adaptation/objective registry, CPU fallback, VRAM budgeting — **§7.6 rewritten in Rev. 3** into the canonical **five**-stage verification sequence (host CUDA/PyTorch → BitsAndBytes → model load/forward-pass → Docker GPU visibility → model load+train inside the actual worker container), explicit that Docker GPU compatibility is only "verified" after the fifth stage. |
| 8 | [08-docker-architecture.md](08-docker-architecture.md) | Compose topology, WSL2/Linux prerequisites, backups, health checks — **§8.8 reframed in Rev. 3** as the Stage-4 sub-checklist of §7's canonical sequence, not its own count. |
| 9 | [09-implementation-roadmap.md](09-implementation-roadmap.md) | Phased build order — **Rev. 3 renumbers every hardware-stage reference** to match §7.6 exactly and adds tombstone/RAG-eval/concurrency checks to the relevant gates. |
| 10 | [10-document-intelligence-and-rag.md](10-document-intelligence-and-rag.md) | Parsing, chunking, embeddings, retrieval, citations — **plus new in Rev. 3: §10.9 the RAG evaluation gate (precision/recall/faithfulness/citation-correctness/latency, a frozen eval set, a baseline procedure) and §10.10 embedding-model migration (versioning, staged re-embedding, no-delete-before-success, rollback, dimension-mismatch rejection).** |
| 11 | [11-changelog-and-open-decisions.md](11-changelog-and-open-decisions.md) | Full changelog for both revisions and ten unresolved decisions. |

## How to read this if you only have five minutes

- **Hardware verification is now unambiguous**: five stages, canonically defined once in
  [07 §7.6](07-ml-execution-and-hardware.md), referenced by number everywhere else. "Docker GPU
  compatibility verified" is a claim that is never made before Stage 5 actually passes inside the
  container — see the real, executed result in
  [PHASE_2_0_HARDWARE_VALIDATION_REPORT.md](../phase-2/PHASE_2_0_HARDWARE_VALIDATION_REPORT.md).
- **File deletion is reliable now, not just atomic-sounding**: a shared tombstone table + async cleanup
  job with retries, applied uniformly to documents, datasets, model artifacts, and checkpoints — see
  [05 §5.12](05-job-execution-and-state-machine.md). This also corrects an inaccurate claim in Revision 2.
- **RAG has a real evaluation gate**: a frozen, reproducible eval set and deterministic metrics (no
  LLM-judge, for reproducibility), with pass/fail thresholds deliberately left for after the first real
  run rather than guessed — see [10 §10.9](10-document-intelligence-and-rag.md).
- **Embedding models can be swapped safely**: versioned per chunk, staged re-embedding, nothing deleted
  until the new index succeeds, single-pointer rollback — see [10 §10.10](10-document-intelligence-and-rag.md).
- **Refresh-token concurrency has an actual security model**: row-locking + an idempotent response
  cache distinguishes legitimate multi-tab concurrency from true reuse structurally, not by a guessed
  time window — see [06 §6.4](06-security-design.md).

## Approval checklist

- [ ] Five-stage hardware verification sequence and its real Phase 2.0 results (07, and the validation report)
- [ ] File-tombstone reliable-deletion design (05 §5.12, 03 §3.8)
- [ ] RAG evaluation gate: metrics, eval set, and the "thresholds set after first real run" approach (10 §10.9)
- [ ] Embedding-model migration design (10 §10.10)
- [ ] Refresh-token concurrency model (06 §6.4)
- [ ] Everything from Revision 2's checklist, unchanged except where noted above
- [ ] The ten unresolved decisions in §11.2 — flag any that need a decision now rather than later (11)
- [ ] **Whether Phase 2.1 can begin** — see the validation report's final recommendation
