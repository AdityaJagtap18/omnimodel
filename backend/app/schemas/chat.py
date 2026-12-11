from datetime import datetime
from typing import Literal

from app.schemas.common import CamelModel


class ChatDocumentRef(CamelModel):
    """Mirrors the frontend's existing chat.model.ts DocumentRef shape exactly (id/name/fileType/
    sizeLabel) -- the chat UI is preserved unchanged, so the API returns the same shape it always
    rendered, just sourced from a real `documents` row instead of raw File metadata."""

    id: str
    name: str
    file_type: str
    size_label: str


class CitationOut(CamelModel):
    """Additive field from docs/backend/10-document-intelligence-and-rag.md §10.7."""

    document_name: str
    page: int | None
    snippet: str


class MessageOut(CamelModel):
    id: str
    role: Literal["user", "assistant"]
    content: str
    content_format: Literal["text", "json"]
    document: ChatDocumentRef | None = None
    citations: list[CitationOut] | None = None
    model_id: str | None = None
    latency_ms: float | None = None
    token_count: int | None = None
    created_at: datetime


class ConversationSummary(CamelModel):
    id: str
    title: str
    updated_at: datetime
    message_count: int


class ConversationDetail(ConversationSummary):
    messages: list[MessageOut]


class SendMessageRequest(CamelModel):
    content: str
    document_id: str | None = None
    model_id: str


class SendMessageResponse(CamelModel):
    conversation: ConversationDetail
    job_id: str
