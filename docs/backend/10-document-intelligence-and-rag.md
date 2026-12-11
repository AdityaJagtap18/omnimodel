# 10. Document Intelligence and RAG Architecture

*New document, added in response to the architecture review's point 5. Nothing here existed in the
original architecture set — Phase 1's Documents/Chat screens only implied "a document gets attached to a
chat message," with no retrieval design behind it. This fills that gap before implementation, modularly,
so the embedding model and vector store are swappable without touching the API contract or the frontend.*

## 10.1 Pipeline overview

```
upload ──► parse ──► chunk ──► embed ──► store (vector index) ──► retrieve ──► cite
 (API)      (CPU       (CPU       (CPU/GPU    (pluggable           (on chat/      (in
            worker)    worker)    worker,      backend)             compare       ChatMessage
                                   small model)                      request)      response)
```

Every stage after "upload" runs in the `default` (CPU) RQ queue **except embedding**, which is
configurable: a small sentence-embedding model (the kind used here, e.g. a ~100–400M-parameter
bi-encoder) runs acceptably on CPU, so it defaults to the `default` queue to avoid contending with
training/inference for the single GPU slot; a config flag (`EMBEDDING_DEVICE=cuda`) can move it to the
`gpu` queue later if a larger embedding model is ever adopted. This is a deployment-config choice, not an
architectural fork — `ml/embeddings.py` is written against a device-agnostic interface either way.

## 10.2 Document parsing and text extraction

- `ml/document_parser.py`: format-dispatched (`PDF → pdfplumber/pypdf`, `DOCX → python-docx`,
  `TXT/MD → read directly`). Output is a list of `{page_number, text}` blocks, not a single flattened
  string — page numbers are needed later for citations (§10.7).
- Scanned/image-only PDFs (no extractable text layer) are detected (near-empty extraction result) and
  flagged `status: "needs_ocr"` rather than silently producing an empty document — OCR itself
  (e.g. Tesseract) is **out of scope for the initial Phase 2 cut** and tracked as a follow-up, not
  claimed as implemented; a `needs_ocr` document is visible in the UI's existing `status` field
  (`DocumentRef`/`UploadedDocument` already has one) with no new UI required.
- Parse failures (corrupt file, unsupported format despite passing the upload MIME check) set
  `status: "failed"` with a user-safe `error` message, following the same job-failure pattern as §5.3.

## 10.3 Chunking strategy

- Fixed-size, overlap-based chunking on the extracted text: ~500 tokens per chunk, 50-token overlap,
  chunk boundaries snapped to sentence breaks where possible (avoids splitting mid-sentence, which hurts
  both embedding quality and citation readability). Implemented with a tokenizer-aware splitter (the
  base model's own tokenizer, so chunk sizes are accurate token counts, not character-count guesses).
- Each chunk retains its source `page_number` (and, for a dataset's own documents used in fine-tuning
  QA later, its originating row id) so a citation can point at "page 3 of invoice_4587.pdf," not just
  "this document."
- Chunking parameters live in one config object (`ChunkingConfig(size=500, overlap=50)`), not scattered
  constants — changing chunk size later is a one-value change, not a refactor.

## 10.4 Embedding model registry

Mirrors the adaptation-method registry pattern from
[07-ml-execution-and-hardware.md §7.1](07-ml-execution-and-hardware.md) deliberately, for the same
reason: a server-authoritative list of what's actually available, not a hardcoded single choice.

```python
# ml/embeddings.py
@dataclass
class EmbeddingModelDescriptor:
    id: str                 # "bge-small-en" | "e5-base" | ...
    dim: int                # vector dimensionality — must match the vector store's collection config
    device: Literal["cpu", "cuda"]
    max_tokens: int

EMBEDDING_REGISTRY: dict[str, EmbeddingModelDescriptor] = {
    "bge-small-en": EmbeddingModelDescriptor("bge-small-en", 384, "cpu", 512),   # default
}
```

- `platform_settings` gains one field, `embedding_model_id`, editable the same way
  `mlflow_tracking_url` already is — changing the embedding model is a settings change plus a
  **required re-embedding job** for existing documents (the registry records which model produced each
  stored vector, so a mismatch is detectable, not silently wrong — see `document_chunks.embedding_model_id`
  in §10.5).
- Only one model is wired up initially (a small, CPU-friendly bi-encoder) — the registry exists so adding
  a second, better model later, or swapping to a GPU-hosted one, is additive, matching the brief's
  "keep this modular so embedding and vector-store implementations can be changed later" instruction
  literally.

## 10.5 Vector storage

- **Backend abstraction first**: `ml/vector_store.py` defines a small interface —
  `upsert(chunks: list[Chunk]) -> None`, `query(vector, top_k, filters) -> list[ScoredChunk]`,
  `delete(document_id) -> None` — implemented by exactly one concrete class initially.
- **Initial implementation: pgvector**, as an extension on the **same Postgres instance** already in the
  architecture (one database engine to operate, consistent with the brief's existing stack and the
  Docker Compose design — no new service added to §8's topology). A `document_chunks` table:

```python
class DocumentChunk(Base):
    __tablename__ = "document_chunks"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)  # denormalized for fast filtering, see §10.6
    page_number: Mapped[int]
    chunk_index: Mapped[int]
    text: Mapped[str]
    embedding_model_id: Mapped[str]
    embedding: Mapped[Vector] = mapped_column(Vector(384))   # pgvector type; dim must match the registry entry
    created_at: Mapped[datetime]
```

  with an `ivfflat`/`hnsw` index on `embedding` for approximate nearest-neighbor search at query time.
- **Why pgvector over a dedicated vector DB (Qdrant/Weaviate/Milvus) for Phase 2**: the document corpus
  size implied by the current UI (a handful of uploaded PDFs per user, not a multi-million-document
  corpus) doesn't need a separate specialized store yet, and adding one would mean a new Compose service,
  a new backup target, and a new failure mode, for no benefit at this scale. The `VectorStore` interface
  is exactly what makes swapping to a dedicated store later (if corpus size or latency ever demands it) a
  new implementation of one interface, not a rewrite of the retrieval or chat code that calls it.

## 10.6 Retrieval strategy and metadata filtering / user-level isolation

- **Retrieval call**: embed the user's chat prompt with the same registry model used for the matching
  document's chunks (mismatch is rejected, not silently run), then `vector_store.query(vector, top_k=5,
  filters={owner_id: current_user.id, document_id: attached_document_id_if_any})`.
- **User-level isolation is enforced at the query layer, not just the API layer**: every retrieval call
  passes `owner_id` as a mandatory filter (not an optional one a caller could omit) — `document_chunks`
  carries the denormalized `owner_id` specifically so this filter never requires a join, and so a bug in
  a *different* part of the code can't accidentally retrieve another user's chunks by forgetting a join
  condition. This is the same ownership principle as §3.5/§6.9, applied to the vector store specifically
  because a vector similarity query has no natural place to "forget" a `WHERE` clause the way a careless
  ORM query might — making the filter structurally mandatory closes that gap.
- **Scope of retrieval in the current UI**: Chat's "attach a document" flow retrieves only from *that*
  attached document (`document_id` filter), matching today's one-document-per-message UX exactly — no
  change to how the user interacts with Chat. A broader "search all my documents" mode is a natural
  future extension of the same `VectorStore.query()` call (drop the `document_id` filter, keep
  `owner_id`) but is not required by, or built for, the current screens.
- **Hybrid re-ranking** (combining vector similarity with a keyword/BM25 pass) is noted as a future
  quality improvement, not built in Phase 2 — top-k cosine similarity alone is the initial retrieval
  strategy, consistent with not over-building beyond what the current UI needs.

## 10.7 Source citations in generated answers

- The inference job (`workers/jobs/inference.py`, same job that produces a chat reply per
  [05-job-execution-and-state-machine.md §5.4](05-job-execution-and-state-machine.md)) receives the
  retrieved chunks as context, and the LLM is prompted to answer **using only that context**, with the
  worker separately recording which chunk ids were actually included in the prompt (not asking the model
  to self-report citations, which is unreliable) — the citation list is deterministic metadata the
  worker already has, not something extracted from the model's free-text output.
- This becomes the additive `citations?: {documentName: string, page: number, snippet: string}[]` field
  on `ChatMessage` flagged in [02-integration-matrix.md §0.1](02-integration-matrix.md#01-where-an-adapter-is-used-instead-of-forcing-the-shape)
  — `ChatService`'s adapter builds this from the raw `{chunkId, documentId, score, text}` the backend
  returns, so the component only ever sees a short, renderable list, not retrieval internals. Rendering
  the citation list in the chat bubble is a small, additive UI change (a line of document name + page
  under the assistant's message) that doesn't touch the existing message layout otherwise.

## 10.8 Document reprocessing and deletion

- **Reprocessing** (re-parse + re-chunk + re-embed) is triggered automatically when: the embedding model
  changes (§10.9/§10.10 below), or explicitly via a new admin/owner action if a parse previously failed
  or produced `needs_ocr`. Reprocessing deletes the document's existing `document_chunks` rows and
  re-runs the pipeline from §10.1 — it's the same upload-processing job, re-enqueued, not a separate code
  path.
- **Deletion**: `DELETE /documents/{id}` (already in the API spec, §4.6) cascades to `document_chunks`
  via `ON DELETE CASCADE` (consistent with §3.6's constraint table) **in the same transaction that marks
  the document deleted** — so a deleted document can never still be retrieved from, its chunk rows are
  gone atomically with the parent row. The *physical* file under `STORAGE_ROOT` is a separate concern
  from the chunk rows: it is **not** deleted in that transaction (a DB transaction cannot atomically
  delete a filesystem artifact — corrected in this revision; an earlier draft of this document implied
  otherwise). The same request that commits the row/chunk deletion also inserts a `file_tombstones` row,
  and the file itself is removed asynchronously and reliably via
  [05-job-execution-and-state-machine.md §5.12](05-job-execution-and-state-machine.md)'s tombstone/cleanup
  workflow — the retrieval-isolation guarantee above depends only on the DB rows being gone, not on the
  file's removal timing, so this doesn't weaken it.

## 10.9 RAG retrieval-quality evaluation gate

> **New in this revision.** Nothing in the original document defined how retrieval/generation quality is
> actually measured before a phase is allowed to call RAG "working." This closes that gap with a small,
> reproducible evaluation harness and an explicit go/no-go gate, added to the roadmap at Phase 2.4b.

**Evaluation dataset**: a small, fixed, version-controlled set — not the live document corpus, which
would make results non-reproducible run to run. Concretely: 5 of the existing seed documents already
implied by the Phase 1 mock data's document references (e.g. `invoice_4587.pdf`, `contract_088.pdf`,
`po_2231.pdf`, plus two more added for coverage), each paired with 4–6 hand-written
`{question, expected_answer, expected_source_chunk_ids}` triples — roughly 25–30 QA pairs total,
committed to the repo as `backend/tests/fixtures/rag_eval_set.jsonl`. Small enough to run in seconds on
CPU, large enough to catch an obviously broken retrieval or chunking change. This set is **frozen**
once created — a question is added to it deliberately (and the baseline re-run), never edited silently,
so a quality regression is comparable against a stable number over time.

**Metrics, each with a concrete computation**:

| Metric | Computation |
|---|---|
| Retrieval precision@k | Of the top-`k` chunks returned for a question, the fraction whose id is in `expected_source_chunk_ids`. |
| Retrieval recall@k | Of `expected_source_chunk_ids`, the fraction present in the top-`k` returned. |
| Context relevance | A simple lexical-overlap or embedding-similarity score between each retrieved chunk and the question (no LLM-as-judge in the initial pass — see below for why), averaged over the retrieved set. |
| Answer faithfulness | Whether every factual claim in the generated answer is traceable to a retrieved chunk's text — checked by a **deterministic substring/entailment-lite heuristic** initially (e.g. numeric values and named entities in the answer must appear in the cited chunks), not an LLM-judge, for the same reproducibility reason as below. |
| Citation correctness | Whether the `citations` field (§10.7) returned for an answer matches `expected_source_chunk_ids` (precision/recall on citations specifically, distinct from retrieval precision/recall, since a citation bug could exist even if retrieval itself is correct). |
| Retrieval latency | Wall-clock time of `vector_store.query()` alone, measured over the eval set, reported as p50/p95. |
| End-to-end response latency | Wall-clock time from `POST /conversations/{id}/messages` to a completed assistant `ChatMessage`, p50/p95, over the eval set. |

**Why not an LLM-as-judge for faithfulness/relevance in the initial pass**: an LLM-judge score is
useful but is itself a nondeterministic measurement — re-running the same eval twice can give different
numbers, which fights the "do not fabricate evaluation results" / reproducibility requirement. The
initial baseline procedure uses only deterministic, rerunnable checks (substring/entailment-lite,
lexical/embedding overlap against a fixed embedding model and seed). An LLM-judge pass is noted as a
**future, clearly-labeled addition** (its own metric column, reported separately, never blended into the
deterministic numbers) once the deterministic baseline is established and stable.

**Baseline evaluation procedure**:

```
backend/tests/eval/run_rag_eval.py --eval-set backend/tests/fixtures/rag_eval_set.jsonl \
                                     --embedding-model bge-small-en \
                                     --top-k 5 \
                                     --out docs/phase-2/rag_eval_baseline.json
```

Run once, after Phase 2.4b's retrieval pipeline is wired up and before it's relied on by Phase 2.9's
chat inference, against the frozen eval set above, on real (not fabricated) retrieval/generation output.
Its output — the actual measured numbers, with the date, embedding model id, and git commit they were
measured against — is committed as `docs/phase-2/rag_eval_baseline.json` and referenced from the Phase
2.0-style validation report convention (status PASS/FAIL per metric against a threshold set when the
baseline is first established, not invented in advance of having run it once for real).

**Gate** (added to [09-implementation-roadmap.md](09-implementation-roadmap.md) Phase 2.4b): the
baseline run must execute successfully end-to-end and produce a committed results file before Phase 2.9
(real chat/comparison inference) is allowed to depend on retrieval quality being adequate — a qualitative
threshold (e.g. "retrieval recall@5 ≥ 0.8 on this eval set") is set once the *first real run's actual
number* is known, not guessed beforehand; if the first real run comes in low, that is a legitimate
Phase 2.4b finding to fix (chunking parameters, embedding model choice), not a reason to lower the bar
silently.

## 10.10 Embedding-model migration

> **New in this revision**, expanding §10.4's registry concept into a full migration design — the
> original document named one embedding model but didn't say what happens when it's replaced.

**Versioning and dimension tracking**: every `document_chunks` row already carries
`embedding_model_id` (§10.5); this is now formally the join key for migration logic, and
`EMBEDDING_REGISTRY` (§10.4) is the single place a model's `dim` is declared. A query is **rejected**,
not silently run, if the dimension of the query vector (from whichever model embedded the incoming
question) doesn't match the dimension of the collection/partition being searched —
`vector_store.query()` checks `embedding_model_id` equality as part of its mandatory filter set
(alongside `owner_id`, §10.6), so a mismatched-dimension comparison can never reach pgvector's distance
operator in the first place, which is also where a raw dimension mismatch would otherwise throw an
opaque DB-level error instead of a clear application-level one.

**Separate indexing per embedding-model version, not in-place replacement**: `document_chunks` gains an
index on `(document_id, embedding_model_id)`, and conceptually each embedding model id is its own
logical collection sharing the one physical table (pgvector doesn't need separate tables for this — a
`WHERE embedding_model_id = ?` filter on an indexed column is sufficient at this corpus scale; a
dedicated vector DB implementation of `VectorStore`, if ever adopted per §10.5, would use that store's
native collection/namespace concept for the same separation).

**Staged re-embedding workflow**, when `platform_settings.embedding_model_id` changes:

1. The new model id is recorded, but the **old model's chunks are not deleted**. Both coexist in
   `document_chunks`, distinguished by `embedding_model_id`.
2. A backfill job (`workers/jobs/reembed.py`, CPU/`default` queue per §10.1's device guidance) walks
   every existing document and produces a *second* set of chunk rows under the new
   `embedding_model_id` — this is additive, not a rewrite of the existing rows.
3. Retrieval continues reading from the **old** model's chunks (a `platform_settings.active_embedding_
   model_id` pointer, separate from `embedding_model_id` which is just "the new default for new
   uploads") until the backfill job reports 100% completion with no failures.
4. Only once the backfill succeeds for the whole corpus does `active_embedding_model_id` flip to the
   new model — a single-row config update, not a data migration — and retrieval starts reading the new
   model's chunks. **Old chunks are not deleted at this point either**; they're simply no longer the
   active set.
5. **Rollback**: because the old chunks were never deleted in step 1–4, rolling back is just flipping
   `active_embedding_model_id` back to the old model id — no re-embedding, no data loss, reversible at
   any point up to whenever the old chunks are eventually garbage-collected (step 6).
6. **Cleanup of the superseded model's chunks** happens only as a deliberate, later, separate admin
   action (routed through the same §5.12 tombstone workflow, `entity_type: "embedding_chunks"`) — never
   automatically on migration, specifically so rollback stays possible for as long as an operator wants
   that safety margin.

**Preventing incompatible vector dimensions from being queried together**, restated concretely: because
step 3–4 above means exactly one `active_embedding_model_id` is ever used for a given retrieval call,
and the query vector is always produced by that same active model, a cross-dimension comparison is
structurally impossible during normal operation — the only way it could occur is a bug that queries with
a stale cached model id, which the explicit dimension-equality check at the top of this section catches
as a hard rejection rather than a silent wrong-distance computation.
