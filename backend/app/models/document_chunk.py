import uuid
from datetime import datetime, timezone

from pgvector.sqlalchemy import Vector
from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

EMBEDDING_DIM = 384  # must match app.ml.embeddings.EMBEDDING_REGISTRY["bge-small-en"].dim


class DocumentChunk(Base):
    """Text extraction + chunking (Phase 2.4) plus embeddings (Phase 2.4b,
    docs/backend/10-document-intelligence-and-rag.md §10.5). owner_id is denormalized from the
    parent document specifically so retrieval's owner-scope filter never needs a join (§10.6) —
    a correctness requirement, not an optimization. embedding is nullable: a chunk exists the
    moment it's parsed, embedding is filled in by a second step of the same job."""

    __tablename__ = "document_chunks"
    __table_args__ = (Index("ix_document_chunks_document_embedding_model", "document_id", "embedding_model_id"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    char_start: Mapped[int] = mapped_column(Integer, nullable=False)
    char_end: Mapped[int] = mapped_column(Integer, nullable=False)
    embedding_model_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
