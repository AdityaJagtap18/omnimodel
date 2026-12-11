"""
Document parsing, chunking and embedding job (Phase 2.4 + 2.4b). Real text extraction via
app.ml.document_parser, real sentence embeddings via app.ml.embeddings — never a fabricated or
random vector. Deleting a document's chunks follows the tombstone path — see
document_service.delete_document, which deletes the chunk rows explicitly and immediately.
"""

import uuid

from sqlalchemy import delete

from app.core.storage import resolve_storage_path
from app.ml.document_parser import NeedsOcrError, ParseError, chunk_pages, extract_pages
from app.ml.embeddings import ACTIVE_EMBEDDING_MODEL_ID, embed_texts
from app.ml.vector_store import upsert_embeddings
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.workers.job_runner import run_job


def run_document_processing(job_id: str, payload: dict) -> None:
    document_id = uuid.UUID(payload["document_id"])

    def _body(db, job):
        document = db.get(Document, document_id)
        if document is None:
            raise ValueError("document row no longer exists")

        # Re-processing (e.g. a retry) must not duplicate chunks.
        db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))

        path = resolve_storage_path(*document.storage_path.split("/"))
        with open(path, "rb") as f:
            file_bytes = f.read()

        try:
            pages = extract_pages(file_bytes, document.file_type)
        except NeedsOcrError as exc:
            document.status = "needs_ocr"
            job.error = str(exc)[:900]
            db.commit()
            job.result = {"document_id": str(document_id), "status": "needs_ocr"}
            return
        except ParseError as exc:
            document.status = "failed"
            job.error = str(exc)[:900]
            db.commit()
            job.result = {"document_id": str(document_id), "status": "failed"}
            return

        chunks = chunk_pages(pages)
        rows = [
            DocumentChunk(
                document_id=document_id,
                owner_id=document.owner_id,
                chunk_index=c.chunk_index,
                page_number=c.page_number,
                text=c.text,
                char_start=c.char_start,
                char_end=c.char_end,
            )
            for c in chunks
        ]
        for row in rows:
            db.add(row)
        db.flush()

        embeddings = embed_texts(ACTIVE_EMBEDDING_MODEL_ID, [c.text for c in chunks])
        upsert_embeddings(db, [row.id for row in rows], embeddings, ACTIVE_EMBEDDING_MODEL_ID)

        document.status = "processed"
        db.commit()
        job.result = {"document_id": str(document_id), "status": "processed", "chunk_count": len(chunks)}

    run_job(job_id, _body)
