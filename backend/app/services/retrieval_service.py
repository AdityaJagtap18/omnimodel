"""
Retrieval service (Phase 2.4b, docs/backend/10-document-intelligence-and-rag.md §10.6). Embeds
the query with the same model used for the target document's chunks, then delegates to the
vector store with mandatory owner-scope filtering. A dimension/model mismatch is rejected, not
silently run (§10.10) — in practice this can't happen yet since only one model is registered,
but the check is structural, not a placeholder for "later."
"""

import uuid

from sqlalchemy.orm import Session

from app.ml.embeddings import ACTIVE_EMBEDDING_MODEL_ID, EMBEDDING_REGISTRY, embed_query
from app.ml.vector_store import ScoredChunk
from app.ml.vector_store import query as vector_query


def retrieve_for_document(
    db: Session, owner_id: uuid.UUID, document_id: uuid.UUID, question: str, top_k: int = 5
) -> list[ScoredChunk]:
    if ACTIVE_EMBEDDING_MODEL_ID not in EMBEDDING_REGISTRY:
        raise ValueError("No active embedding model configured")
    query_vector = embed_query(ACTIVE_EMBEDDING_MODEL_ID, question)
    return vector_query(
        db,
        query_vector=query_vector,
        owner_id=owner_id,
        embedding_model_id=ACTIVE_EMBEDDING_MODEL_ID,
        document_id=document_id,
        top_k=top_k,
    )
