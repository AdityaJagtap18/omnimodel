"""Real chat-reply and model-comparison inference. Runs in worker-gpu (device="cuda:0") or the
CPU-fallback worker (device="cpu") -- see docs/backend/07-ml-execution-and-hardware.md §7.4 and
docs/backend/05-job-execution-and-state-machine.md §5.2. Citations are built from the retrieval
pipeline's own chunk metadata (§10.7), never asked of the model.
"""

import time
import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.base_model import BaseModelEntity
from app.models.conversation import Conversation, Message
from app.models.document import Document
from app.models.trained_model import TrainedModel
from app.services import retrieval_service
from app.workers.job_runner import run_job


def _resolve_model(db: Session, model_id: str) -> tuple[BaseModelEntity, TrainedModel | None]:
    """model_id is either a base model's display_id or a trained model's display_id."""
    trained = db.query(TrainedModel).filter(TrainedModel.display_id == model_id).first()
    if trained is not None:
        base = db.get(BaseModelEntity, trained.base_model_id)
        return base, trained
    base = db.query(BaseModelEntity).filter(BaseModelEntity.display_id == model_id).first()
    if base is None:
        raise ValueError(f"Unknown model id: {model_id!r}")
    return base, None


def _content_format(text: str) -> str:
    import json

    try:
        json.loads(text)
        return "json"
    except (ValueError, TypeError):
        return "text"


def run_chat_inference(job_id: str, payload: dict) -> None:
    conversation_id = uuid.UUID(payload["conversation_id"])
    user_message_id = uuid.UUID(payload["user_message_id"])
    model_id = payload["model_id"]
    document_id = uuid.UUID(payload["document_id"]) if payload.get("document_id") else None
    device = payload["device"]

    def _body(db: Session, job):
        conversation = db.get(Conversation, conversation_id)
        user_message = db.get(Message, user_message_id)
        if conversation is None or user_message is None:
            raise ValueError("conversation or user message no longer exists")

        from app.ml.text_generation import generate_reply, load_model_and_tokenizer

        base, trained = _resolve_model(db, model_id)

        citations = None
        prompt_content = user_message.content
        if document_id is not None:
            chunks = retrieval_service.retrieve_for_document(
                db, owner_id=conversation.user_id, document_id=document_id, question=user_message.content, top_k=3
            )
            if chunks:
                document = db.get(Document, document_id)
                context_block = "\n\n".join(f"[page {c.page_number}] {c.text}" for c in chunks)
                prompt_content = (
                    f"Context from {document.name if document else 'the attached document'}:\n{context_block}\n\n"
                    f"Using only the context above, answer this question: {user_message.content}"
                )
                citations = [
                    {
                        "documentName": document.name if document else "document",
                        "page": c.page_number,
                        "snippet": c.text[:240],
                    }
                    for c in chunks
                ]

        messages = [
            {"role": "system", "content": "You are a helpful assistant for document question-answering and data extraction."},
            {"role": "user", "content": prompt_content},
        ]

        t0 = time.time()
        model, tokenizer = load_model_and_tokenizer(base.source_ref, trained, device)
        try:
            text, token_count = generate_reply(model, tokenizer, messages, device)
        finally:
            del model
            if device.startswith("cuda"):
                import torch

                torch.cuda.empty_cache()
        latency_ms = (time.time() - t0) * 1000

        assistant_message = Message(
            conversation_id=conversation.id,
            role="assistant",
            content=text,
            content_format=_content_format(text),
            model_id=model_id,
            latency_ms=latency_ms,
            token_count=token_count,
            citations=citations,
        )
        db.add(assistant_message)
        conversation.updated_at = datetime.now(timezone.utc)
        db.commit()

        job.result = {"message_id": str(assistant_message.id)}

    run_job(job_id, _body)


def run_compare_inference(job_id: str, payload: dict) -> None:
    prompt = payload["prompt"]
    base_model_id = payload["base_model_id"]
    trained_model_id = payload["trained_model_id"]
    device = payload["device"]

    def _run_one(db: Session, model_id: str) -> dict:
        from app.ml.text_generation import generate_reply, load_model_and_tokenizer

        base, trained = _resolve_model(db, model_id)
        messages = [
            {"role": "system", "content": "You are a helpful assistant for document question-answering and data extraction."},
            {"role": "user", "content": prompt},
        ]
        t0 = time.time()
        model, tokenizer = load_model_and_tokenizer(base.source_ref, trained, device)
        try:
            text, token_count = generate_reply(model, tokenizer, messages, device)
        finally:
            del model
            if device.startswith("cuda"):
                import torch

                torch.cuda.empty_cache()
        latency_ms = (time.time() - t0) * 1000
        label = f"{base.name} (Untrained)" if trained is None else f"{base.name} ({trained.adaptation_method.upper()})"
        return {
            "modelId": model_id,
            "modelLabel": label,
            "response": text,
            "latencyMs": latency_ms,
            "tokenCount": token_count,
        }

    def _body(db: Session, job):
        base_result = _run_one(db, base_model_id)
        trained_result = _run_one(db, trained_model_id)
        job.result = {"base": base_result, "trained": trained_result}

    run_job(job_id, _body)
