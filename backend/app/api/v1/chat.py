import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.deps import get_current_user, get_db
from app.models.conversation import Conversation, Message
from app.models.document import Document
from app.models.user import User
from app.schemas.chat import (
    ChatDocumentRef,
    ConversationDetail,
    ConversationSummary,
    MessageOut,
    SendMessageRequest,
    SendMessageResponse,
)
from app.services import chat_service

router = APIRouter(prefix="/conversations", tags=["chat"])


def _to_summary(row: Conversation, message_count: int) -> ConversationSummary:
    return ConversationSummary(id=str(row.id), title=row.title, updated_at=row.updated_at, message_count=message_count)


def _to_message_out(db: Session, row: Message) -> MessageOut:
    document = None
    if row.document_id is not None:
        doc = db.get(Document, row.document_id)
        if doc is not None:
            document = ChatDocumentRef(**chat_service.to_document_ref(doc))
    return MessageOut(
        id=str(row.id),
        role=row.role,
        content=row.content,
        content_format=row.content_format,
        document=document,
        citations=row.citations,
        model_id=row.model_id,
        latency_ms=row.latency_ms,
        token_count=row.token_count,
        created_at=row.created_at,
    )


def _to_detail(db: Session, row: Conversation) -> ConversationDetail:
    messages = chat_service.get_messages(db, row.id)
    return ConversationDetail(
        id=str(row.id),
        title=row.title,
        updated_at=row.updated_at,
        message_count=len(messages),
        messages=[_to_message_out(db, m) for m in messages],
    )


@router.get("", response_model=list[ConversationSummary])
def list_conversations(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = chat_service.list_conversations(db, user.id)
    counts = chat_service.count_messages_by_conversation(db, [c.id for c in rows])
    return [_to_summary(c, counts.get(c.id, 0)) for c in rows]


@router.post("", response_model=ConversationDetail, status_code=status.HTTP_201_CREATED)
def create_conversation(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    conv = chat_service.create_conversation(db, user.id)
    return _to_detail(db, conv)


@router.get("/{conversation_id}", response_model=ConversationDetail)
def get_conversation(conversation_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        conv = chat_service.get_conversation(db, conversation_id, user.id)
    except chat_service.NotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    return _to_detail(db, conv)


@router.post("/{conversation_id}/messages", response_model=SendMessageResponse, status_code=status.HTTP_202_ACCEPTED)
def send_message(
    conversation_id: uuid.UUID,
    body: SendMessageRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        conv, job = chat_service.send_message(
            db, user.id, conversation_id, body.content, body.document_id, body.model_id
        )
    except chat_service.NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except chat_service.ValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    return SendMessageResponse(conversation=_to_detail(db, conv), job_id=str(job.id))
