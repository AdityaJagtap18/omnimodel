"""
pgvector-backed vector store (Phase 2.4b, docs/backend/10-document-intelligence-and-rag.md §10.5).
Owner-scope and embedding-model-scope filtering here is mandatory, not optional — see §10.6 — so
a caller cannot accidentally retrieve another user's chunks by omitting a filter.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.document_chunk import DocumentChunk


@dataclass
class ScoredChunk:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    page_number: int | None
    chunk_index: int
    text: str
    score: float  # cosine similarity, higher is more similar


class EmbeddingModelMismatchError(Exception):
    """Raised when a query vector's embedding model doesn't match the chunks being searched —
    rejected explicitly rather than silently computing a meaningless cross-model distance."""


def upsert_embeddings(
    db: Session, chunk_ids: list[uuid.UUID], embeddings: list[list[float]], embedding_model_id: str
) -> None:
    if len(chunk_ids) != len(embeddings):
        raise ValueError("chunk_ids and embeddings must be the same length")
    rows = db.execute(select(DocumentChunk).where(DocumentChunk.id.in_(chunk_ids))).scalars().all()
    by_id = {r.id: r for r in rows}
    for chunk_id, vector in zip(chunk_ids, embeddings):
        row = by_id.get(chunk_id)
        if row is None:
            continue
        row.embedding = vector
        row.embedding_model_id = embedding_model_id


def query(
    db: Session,
    query_vector: list[float],
    owner_id: uuid.UUID,
    embedding_model_id: str,
    document_id: uuid.UUID | None = None,
    top_k: int = 5,
) -> list[ScoredChunk]:
    """Mandatory owner_id + embedding_model_id filters — see module docstring. document_id is an
    optional additional filter matching Chat's current one-document-per-message UX (§10.6)."""
    stmt = (
        select(DocumentChunk, DocumentChunk.embedding.cosine_distance(query_vector).label("distance"))
        .where(DocumentChunk.owner_id == owner_id)
        .where(DocumentChunk.embedding_model_id == embedding_model_id)
        .where(DocumentChunk.embedding.is_not(None))
    )
    if document_id is not None:
        stmt = stmt.where(DocumentChunk.document_id == document_id)
    stmt = stmt.order_by("distance").limit(top_k)

    results = db.execute(stmt).all()
    return [
        ScoredChunk(
            chunk_id=row.id,
            document_id=row.document_id,
            page_number=row.page_number,
            chunk_index=row.chunk_index,
            text=row.text,
            score=1.0 - distance,
        )
        for row, distance in results
    ]


def delete_for_document(db: Session, document_id: uuid.UUID) -> None:
    """Chunks also cascade on the FK (ON DELETE CASCADE), but the document-service delete path
    deletes rows explicitly in the same transaction as the document soft-delete (§10.8) so the
    isolation guarantee doesn't depend on timing of the cascade vs. the commit."""
    from sqlalchemy import delete

    db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))
