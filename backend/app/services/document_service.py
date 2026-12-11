import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.storage import UnsafeFilenameError, safe_server_filename, save_bytes, sha256_bytes
from app.models.document import Document
from app.services.outbox_service import enqueue_job
from app.services.tombstone_service import mark_for_deletion

settings = get_settings()

ALLOWED_DOCUMENT_EXTENSIONS = {"pdf", "docx", "txt"}


class NotFoundError(Exception):
    pass


class ForbiddenError(Exception):
    pass


class ValidationError(Exception):
    def __init__(self, message: str, code: str):
        super().__init__(message)
        self.code = code


class DuplicateUploadError(Exception):
    def __init__(self, existing_id: uuid.UUID):
        self.existing_id = existing_id


def _extension_of(filename: str) -> str:
    return filename.rsplit(".", 1)[-1].lower() if "." in filename else ""


def upload_document(db: Session, owner_id: uuid.UUID, original_filename: str, file_bytes: bytes) -> Document:
    if len(file_bytes) == 0:
        raise ValidationError("Uploaded file is empty", "empty_file")
    if len(file_bytes) > settings.max_document_upload_bytes:
        raise ValidationError("File exceeds the maximum document upload size", "file_too_large")

    extension = _extension_of(original_filename)
    if extension not in ALLOWED_DOCUMENT_EXTENSIONS:
        raise ValidationError(f"Unsupported document file type: .{extension}", "unsupported_file_type")

    checksum = sha256_bytes(file_bytes)
    existing = db.execute(
        select(Document).where(
            Document.checksum_sha256 == checksum,
            Document.owner_id == owner_id,
            Document.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise DuplicateUploadError(existing.id)

    document_id = uuid.uuid4()
    try:
        server_filename = safe_server_filename(original_filename, extension)
    except UnsafeFilenameError as exc:
        raise ValidationError("Filename contains path traversal or separator characters", "unsafe_filename") from exc
    storage_uri = save_bytes("documents", str(document_id), server_filename, file_bytes)

    row = Document(
        id=document_id,
        owner_id=owner_id,
        name=original_filename,
        file_type=extension,
        size_bytes=len(file_bytes),
        checksum_sha256=checksum,
        storage_path=storage_uri,
        status="pending",
        uploaded_at=datetime.now(timezone.utc),
    )
    db.add(row)
    db.flush()

    enqueue_job(
        db,
        kind="document_processing",
        # Not "default": this job's embedding step (app.ml.embeddings.embed_texts) needs
        # sentence-transformers/torch, which worker-cpu (the "default" queue's worker) deliberately
        # never installs (docs/backend/08-docker-architecture.md §8.2). "cpu-inference" is the
        # queue whose worker does carry that stack (same image as worker-gpu, see
        # docker-compose.yml), and is CPU-capable everywhere -- including a no-GPU deployment that
        # has no "gpu"-queue worker at all.
        queue="cpu-inference",
        payload={"document_id": str(document_id)},
        entity_type="document",
        entity_id=document_id,
        created_by=owner_id,
        idempotency_key=f"document_processing:{document_id}",
    )
    db.commit()
    db.refresh(row)
    return row


def list_documents(db: Session, owner_id: uuid.UUID) -> list[Document]:
    return list(
        db.execute(
            select(Document)
            .where(Document.owner_id == owner_id, Document.deleted_at.is_(None))
            .order_by(Document.uploaded_at.desc())
        )
        .scalars()
        .all()
    )


def get_document(db: Session, document_id: uuid.UUID, owner_id: uuid.UUID) -> Document:
    row = db.get(Document, document_id)
    if row is None or row.deleted_at is not None:
        raise NotFoundError(document_id)
    if row.owner_id != owner_id:
        # 404, not 403, to avoid confirming the id exists — docs/backend/06-security-design.md §6.9
        raise NotFoundError(document_id)
    return row


def delete_document(db: Session, document_id: uuid.UUID, owner_id: uuid.UUID) -> None:
    from app.ml.vector_store import delete_for_document

    row = get_document(db, document_id, owner_id)
    row.deleted_at = datetime.now(timezone.utc)
    row.status = "archived"
    delete_for_document(db, row.id)
    mark_for_deletion(db, "document", row.id, row.storage_path)
    db.commit()


def get_chunks(db: Session, document_id: uuid.UUID, limit: int = 3) -> tuple[int, list]:
    """Real chunk count + a small real preview — never fabricated. Returns ([], 0) for a
    document that hasn't been processed (or that produced no chunks, e.g. needs_ocr/failed)."""
    from app.models.document_chunk import DocumentChunk

    total = db.execute(
        select(func.count()).select_from(DocumentChunk).where(DocumentChunk.document_id == document_id)
    ).scalar_one()
    preview = list(
        db.execute(
            select(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.chunk_index)
            .limit(limit)
        )
        .scalars()
        .all()
    )
    return total, preview
