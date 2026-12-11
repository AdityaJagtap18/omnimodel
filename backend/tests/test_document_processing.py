import io

from docx import Document as DocxDocument

from tests.conftest import unique_email
from tests.pdf_builder import build_blank_pdf, build_simple_pdf


def _register_user(client):
    email = unique_email()
    resp = client.post(
        "/api/v1/auth/register", json={"email": email, "password": "correct-password-1", "name": "User"}
    )
    return resp.json()["accessToken"]


def _run_pending_document_job(db_session, document_id: str) -> None:
    import uuid

    from app.models.job import Job
    from app.workers.jobs.document_processing import run_document_processing

    job = (
        db_session.query(Job)
        .filter(Job.entity_type == "document", Job.entity_id == uuid.UUID(document_id))
        .order_by(Job.created_at.desc())
        .first()
    )
    run_document_processing(str(job.id), {"document_id": document_id})


def test_pdf_with_real_text_is_processed_and_chunked(client, db_session):
    token = _register_user(client)
    pdf_bytes = build_simple_pdf("Hello World from DocuTune " * 50)  # long enough to force 2 chunks

    resp = client.post(
        "/api/v1/documents",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("invoice.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
    )
    assert resp.status_code == 202
    document_id = resp.json()["id"]
    assert resp.json()["status"] == "pending"

    _run_pending_document_job(db_session, document_id)

    detail = client.get(f"/api/v1/documents/{document_id}", headers={"Authorization": f"Bearer {token}"})
    assert detail.status_code == 200
    body = detail.json()
    assert body["status"] == "processed"
    assert body["chunkCount"] >= 1
    assert "Hello World from DocuTune" in body["chunkPreview"][0]["text"]
    assert body["chunkPreview"][0]["pageNumber"] == 1


def test_scanned_pdf_with_no_text_is_flagged_needs_ocr(client, db_session):
    token = _register_user(client)
    pdf_bytes = build_blank_pdf()

    resp = client.post(
        "/api/v1/documents",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("scan.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
    )
    document_id = resp.json()["id"]

    _run_pending_document_job(db_session, document_id)

    detail = client.get(f"/api/v1/documents/{document_id}", headers={"Authorization": f"Bearer {token}"})
    assert detail.json()["status"] == "needs_ocr"
    assert detail.json()["chunkCount"] == 0


def test_corrupt_pdf_is_marked_failed_not_silently_empty(client, db_session):
    token = _register_user(client)
    resp = client.post(
        "/api/v1/documents",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("broken.pdf", io.BytesIO(b"%PDF-1.4\nnot a real pdf body"), "application/pdf")},
    )
    document_id = resp.json()["id"]

    _run_pending_document_job(db_session, document_id)

    detail = client.get(f"/api/v1/documents/{document_id}", headers={"Authorization": f"Bearer {token}"})
    assert detail.json()["status"] == "failed"
    assert detail.json()["chunkCount"] == 0


def test_docx_with_real_text_is_processed(client, db_session):
    token = _register_user(client)
    doc = DocxDocument()
    doc.add_paragraph("This is a real paragraph extracted from a real DOCX file.")
    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)

    resp = client.post(
        "/api/v1/documents",
        headers={"Authorization": f"Bearer {token}"},
        files={
            "file": (
                "contract.docx",
                buf,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    document_id = resp.json()["id"]

    _run_pending_document_job(db_session, document_id)

    detail = client.get(f"/api/v1/documents/{document_id}", headers={"Authorization": f"Bearer {token}"})
    assert detail.json()["status"] == "processed"
    assert "real paragraph" in detail.json()["chunkPreview"][0]["text"]
    assert detail.json()["chunkPreview"][0]["pageNumber"] is None


def test_reuploading_identical_file_after_delete_is_allowed(client, db_session):
    token = _register_user(client)
    content = io.BytesIO(b"same content twice")

    first = client.post(
        "/api/v1/documents",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("doc.txt", content, "text/plain")},
    )
    assert first.status_code == 202
    document_id = first.json()["id"]

    client.delete(f"/api/v1/documents/{document_id}", headers={"Authorization": f"Bearer {token}"})

    second = client.post(
        "/api/v1/documents",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("doc.txt", io.BytesIO(b"same content twice"), "text/plain")},
    )
    assert second.status_code == 202
    assert second.json()["id"] != document_id


def test_owner_cannot_read_another_users_document(client, db_session):
    token_a = _register_user(client)
    token_b = _register_user(client)

    resp = client.post(
        "/api/v1/documents",
        headers={"Authorization": f"Bearer {token_a}"},
        files={"file": ("mine.txt", io.BytesIO(b"owner-only content"), "text/plain")},
    )
    document_id = resp.json()["id"]

    other = client.get(f"/api/v1/documents/{document_id}", headers={"Authorization": f"Bearer {token_b}"})
    assert other.status_code == 404


def test_reprocessing_a_document_does_not_duplicate_chunks(client, db_session):
    token = _register_user(client)
    pdf_bytes = build_simple_pdf("Some real content")
    resp = client.post(
        "/api/v1/documents",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("doc.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
    )
    document_id = resp.json()["id"]

    _run_pending_document_job(db_session, document_id)
    first_count = client.get(
        f"/api/v1/documents/{document_id}", headers={"Authorization": f"Bearer {token}"}
    ).json()["chunkCount"]

    import uuid

    from app.services.outbox_service import enqueue_job
    from app.workers.jobs.document_processing import run_document_processing

    retry_job = enqueue_job(
        db_session,
        kind="document_processing",
        queue="default",
        payload={"document_id": document_id},
        entity_type="document",
        entity_id=uuid.UUID(document_id),
        created_by=None,
        idempotency_key=f"document_processing_retry:{document_id}",
    )
    db_session.commit()
    run_document_processing(str(retry_job.id), {"document_id": document_id})

    second_count = client.get(
        f"/api/v1/documents/{document_id}", headers={"Authorization": f"Bearer {token}"}
    ).json()["chunkCount"]
    assert second_count == first_count
