import uuid

from fastapi import APIRouter, Depends, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.deps import get_current_user, get_db
from app.models.document import Document
from app.models.user import User
from app.schemas.document import (
    DocumentChunkPreview,
    DocumentDetail,
    DocumentRef,
    DocumentSearchRequest,
    DocumentSearchResult,
)
from app.services import document_service, retrieval_service

router = APIRouter(prefix="/documents", tags=["documents"])


def _to_ref(row: Document) -> DocumentRef:
    return DocumentRef(
        id=str(row.id),
        name=row.name,
        file_type=row.file_type,
        size_bytes=row.size_bytes,
        status=row.status,
        uploaded_at=row.uploaded_at,
    )


@router.get("", response_model=list[DocumentRef])
def list_documents(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return [_to_ref(r) for r in document_service.list_documents(db, user.id)]


@router.get("/{document_id}", response_model=DocumentDetail)
def get_document(document_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        row = document_service.get_document(db, document_id, user.id)
    except document_service.NotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    chunk_count, preview = document_service.get_chunks(db, document_id)
    return DocumentDetail(
        **_to_ref(row).model_dump(by_alias=False),
        chunk_count=chunk_count,
        chunk_preview=[
            DocumentChunkPreview(chunk_index=c.chunk_index, page_number=c.page_number, text=c.text[:300])
            for c in preview
        ],
    )


@router.post("", response_model=DocumentRef, status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    file: UploadFile, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    file_bytes = await file.read()
    try:
        row = document_service.upload_document(db, user.id, file.filename or "upload.txt", file_bytes)
    except document_service.ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail={"detail": str(exc), "code": exc.code}
        ) from exc
    except document_service.DuplicateUploadError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"An identical file was already uploaded as document {exc.existing_id}",
        ) from exc
    return _to_ref(row)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        document_service.delete_document(db, document_id, user.id)
    except document_service.NotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")


@router.post("/{document_id}/search", response_model=list[DocumentSearchResult])
def search_document(
    document_id: uuid.UUID,
    body: DocumentSearchRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Real top-k retrieval for Chat's "attach a document" flow (§10.6). Owner-scoped at the
    query layer, not just here — see app.ml.vector_store.query. Full chat/generation wiring
    (prompting an LLM with this context, producing a ChatMessage.citations field) is Phase 2.9;
    this endpoint proves retrieval quality independent of that, per the Phase 2.4b gate."""
    try:
        document_service.get_document(db, document_id, user.id)
    except document_service.NotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    results = retrieval_service.retrieve_for_document(
        db, owner_id=user.id, document_id=document_id, question=body.query, top_k=body.top_k
    )
    return [
        DocumentSearchResult(
            chunk_id=str(r.chunk_id),
            document_id=str(r.document_id),
            page_number=r.page_number,
            score=r.score,
            text=r.text,
        )
        for r in results
    ]
