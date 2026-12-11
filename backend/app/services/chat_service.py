"""Chat conversations and real inference dispatch.

Device/queue decision (docs/backend/07-ml-execution-and-hardware.md §7.4,
docs/backend/05-job-execution-and-state-machine.md §5.2): inference always targets the "gpu" queue
(cuda:0), *except* when the GPU is currently busy with a running training job -- in that case, a
sub-4B model falls back to a separate "cpu-inference" queue/worker so the user isn't stuck waiting
behind a training run that could take minutes, while anything 4B+ still correctly queues behind it
(the normal, automatic behavior of RQ's single-worker-per-queue model -- no special code needed for
that half of the behavior).

That "gpu busy" heuristic assumes a GPU exists at all. On a deployment with
gpu_acceleration_enabled off (no worker servicing the "gpu" queue at all, see
docker-compose.prod.yml), the GPU is never "busy" by that check's definition, so every model --
including small ones -- would otherwise always route to "gpu" and sit queued forever. When the
platform setting is off, everything routes to "cpu"/"cpu-inference" unconditionally instead,
since that is the only queue with a worker on such a deployment.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ml.hardware import parse_parameter_count_billions
from app.models.base_model import BaseModelEntity
from app.models.conversation import Conversation, Message
from app.models.document import Document
from app.models.job import Job
from app.models.trained_model import TrainedModel
from app.services.outbox_service import enqueue_job
from app.services.settings_service import get_settings

SUB_4B_THRESHOLD = 4.0


class NotFoundError(Exception):
    pass


class ValidationError(Exception):
    pass


def _gpu_busy(db: Session) -> bool:
    return (
        db.query(Job).filter(Job.kind == "training", Job.status == "running").first() is not None
    )


def model_base_model(db: Session, model_id: str) -> BaseModelEntity | None:
    trained = db.query(TrainedModel).filter(TrainedModel.display_id == model_id).first()
    if trained is not None:
        return db.get(BaseModelEntity, trained.base_model_id)
    return db.query(BaseModelEntity).filter(BaseModelEntity.display_id == model_id).first()


def _is_sub_4b(db: Session, model_id: str) -> bool:
    base = model_base_model(db, model_id)
    if base is None:
        return False
    try:
        return parse_parameter_count_billions(base.parameter_count) < SUB_4B_THRESHOLD
    except ValueError:
        return False  # unparseable ("unknown") -- never assume small, correctly queues behind the GPU


def pick_device_and_queue(db: Session, model_id: str) -> tuple[str, str]:
    if not get_settings(db).gpu_acceleration_enabled:
        return "cpu", "cpu-inference"
    if _gpu_busy(db) and _is_sub_4b(db, model_id):
        return "cpu", "cpu-inference"
    return "cuda:0", "gpu"


def _size_label(size_bytes: int) -> str:
    return f"{size_bytes / 1024:.0f} KB" if size_bytes < 1024 * 1024 else f"{size_bytes / 1024 / 1024:.1f} MB"


def list_conversations(db: Session, user_id: uuid.UUID) -> list[Conversation]:
    return list(
        db.execute(
            select(Conversation).where(Conversation.user_id == user_id).order_by(Conversation.updated_at.desc())
        ).scalars()
    )


def count_messages_by_conversation(db: Session, conversation_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    """One aggregate query for every conversation's message count -- avoids an N+1 query per row
    on the conversation list (found necessary during the Phase 2.10 regression pass: the Chat
    History screen was showing "0 messages" for every conversation except whichever one happened
    to already be loaded in memory, since the list endpoint previously carried no count at all)."""
    if not conversation_ids:
        return {}
    rows = db.execute(
        select(Message.conversation_id, func.count(Message.id))
        .where(Message.conversation_id.in_(conversation_ids))
        .group_by(Message.conversation_id)
    ).all()
    return {row[0]: row[1] for row in rows}


def create_conversation(db: Session, user_id: uuid.UUID) -> Conversation:
    conv = Conversation(user_id=user_id)
    db.add(conv)
    db.commit()
    return conv


def get_conversation(db: Session, conversation_id: uuid.UUID, user_id: uuid.UUID) -> Conversation:
    conv = db.get(Conversation, conversation_id)
    if conv is None or conv.user_id != user_id:
        raise NotFoundError("Conversation not found")
    return conv


def get_messages(db: Session, conversation_id: uuid.UUID) -> list[Message]:
    return list(
        db.execute(select(Message).where(Message.conversation_id == conversation_id).order_by(Message.created_at))
        .scalars()
    )


def send_message(
    db: Session, user_id: uuid.UUID, conversation_id: uuid.UUID, content: str, document_id: str | None, model_id: str
) -> tuple[Conversation, Job]:
    conv = get_conversation(db, conversation_id, user_id)

    doc_uuid: uuid.UUID | None = None
    if document_id:
        doc_uuid = uuid.UUID(document_id)
        doc = db.get(Document, doc_uuid)
        if doc is None or doc.owner_id != user_id:
            raise NotFoundError("Document not found")
        if doc.status != "processed":
            raise ValidationError(f"Document is not ready yet (status: {doc.status}).")

    if model_base_model(db, model_id) is None:
        raise ValidationError(f"Unknown model: {model_id}")

    is_first_message = len(get_messages(db, conv.id)) == 0

    user_message = Message(
        conversation_id=conv.id, role="user", content=content, content_format="text", document_id=doc_uuid
    )
    db.add(user_message)
    if is_first_message:
        conv.title = content[:40]
    conv.updated_at = datetime.now(timezone.utc)
    db.flush()

    device, queue = pick_device_and_queue(db, model_id)
    job = enqueue_job(
        db,
        kind="chat_inference",
        queue=queue,
        payload={
            "conversation_id": str(conv.id),
            "user_message_id": str(user_message.id),
            "model_id": model_id,
            "document_id": document_id,
            "device": device,
        },
        entity_type="conversation",
        entity_id=conv.id,
        created_by=user_id,
    )
    db.commit()
    return conv, job


def to_document_ref(doc: Document) -> dict:
    return {"id": str(doc.id), "name": doc.name, "fileType": doc.file_type.upper(), "sizeLabel": _size_label(doc.size_bytes)}
