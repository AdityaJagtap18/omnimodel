from datetime import datetime
from typing import Literal

from app.schemas.common import CamelModel

DocumentStatus = Literal["uploaded", "pending", "processing", "processed", "needs_ocr", "failed", "archived"]


class DocumentRef(CamelModel):
    id: str
    name: str
    file_type: Literal["pdf", "docx", "txt"]
    size_bytes: int
    status: DocumentStatus
    uploaded_at: datetime


class DocumentChunkPreview(CamelModel):
    chunk_index: int
    page_number: int | None
    text: str


class DocumentDetail(DocumentRef):
    chunk_count: int
    chunk_preview: list[DocumentChunkPreview]


class DocumentSearchRequest(CamelModel):
    query: str
    top_k: int = 5


class DocumentSearchResult(CamelModel):
    chunk_id: str
    document_id: str
    page_number: int | None
    score: float
    text: str
