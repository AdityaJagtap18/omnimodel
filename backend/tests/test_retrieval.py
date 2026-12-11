import io

from tests.conftest import unique_email
from tests.pdf_builder import build_simple_pdf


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


def _upload_and_process(client, db_session, token, filename, text):
    resp = client.post(
        "/api/v1/documents",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": (filename, io.BytesIO(build_simple_pdf(text)), "application/pdf")},
    )
    document_id = resp.json()["id"]
    _run_pending_document_job(db_session, document_id)
    return document_id


def test_retrieval_finds_relevant_real_chunk(client, db_session):
    token = _register_user(client)
    document_id = _upload_and_process(
        client, db_session, token, "invoice.pdf", "The total amount due on this invoice is 4582 dollars."
    )

    resp = client.post(
        f"/api/v1/documents/{document_id}/search",
        headers={"Authorization": f"Bearer {token}"},
        json={"query": "What is the total amount due?", "topK": 3},
    )
    assert resp.status_code == 200
    results = resp.json()
    assert len(results) >= 1
    assert "4582" in results[0]["text"]
    assert results[0]["pageNumber"] == 1
    assert 0.0 <= results[0]["score"] <= 1.0


def test_retrieval_never_returns_another_users_chunks(client, db_session):
    token_a = _register_user(client)
    token_b = _register_user(client)

    doc_a = _upload_and_process(
        client, db_session, token_a, "secret_a.pdf", "User A's confidential project codename is Falcon."
    )
    _upload_and_process(client, db_session, token_b, "secret_b.pdf", "User B's confidential project codename is Falcon.")

    resp = client.post(
        f"/api/v1/documents/{doc_a}/search",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"query": "confidential project codename", "topK": 5},
    )
    assert resp.status_code == 200
    results = resp.json()
    assert all(r["documentId"] == doc_a for r in results)
    assert all("User A" in r["text"] for r in results)


def test_retrieval_rejects_search_on_another_users_document(client, db_session):
    token_a = _register_user(client)
    token_b = _register_user(client)
    doc_a = _upload_and_process(client, db_session, token_a, "mine.pdf", "Only user A should see this content.")

    resp = client.post(
        f"/api/v1/documents/{doc_a}/search",
        headers={"Authorization": f"Bearer {token_b}"},
        json={"query": "this content", "topK": 5},
    )
    assert resp.status_code == 404


def test_deleting_document_removes_its_chunks_from_retrieval_immediately(client, db_session):
    token = _register_user(client)
    document_id = _upload_and_process(
        client, db_session, token, "doomed.pdf", "This document will be deleted and must not be searchable after."
    )

    del_resp = client.delete(f"/api/v1/documents/{document_id}", headers={"Authorization": f"Bearer {token}"})
    assert del_resp.status_code == 204

    search_resp = client.post(
        f"/api/v1/documents/{document_id}/search",
        headers={"Authorization": f"Bearer {token}"},
        json={"query": "deleted and must not be searchable", "topK": 5},
    )
    assert search_resp.status_code == 404

    from app.models.document_chunk import DocumentChunk

    remaining = db_session.query(DocumentChunk).filter(DocumentChunk.document_id == document_id).count()
    assert remaining == 0
