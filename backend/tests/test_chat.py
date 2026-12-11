import uuid

from tests.conftest import unique_email
from tests.helpers import promote_to_admin


def _register(client, db_session, admin=False):
    email = unique_email()
    resp = client.post(
        "/api/v1/auth/register", json={"email": email, "password": "correct-password-1", "name": "User"}
    )
    token = resp.json()["accessToken"]
    user_id = resp.json()["user"]["id"]
    if admin:
        promote_to_admin(db_session, email)
        resp2 = client.post("/api/v1/auth/login", json={"email": email, "password": "correct-password-1"})
        token = resp2.json()["accessToken"]
    return token, user_id


def _make_base_model(db_session, parameter_count="1.5B", display_id=None):
    from app.models.base_model import BaseModelEntity

    row = BaseModelEntity(
        id=uuid.uuid4(),
        display_id=display_id or f"base-{uuid.uuid4().hex[:8]}",
        name="Test Base Model",
        family="qwen2",
        parameter_count=parameter_count,
        source="huggingface",
        source_ref="Qwen/Qwen2.5-1.5B-Instruct",
        context_window=4096,
    )
    db_session.add(row)
    db_session.commit()
    return row


def _make_document(db_session, owner_id, status="processed"):
    from app.models.document import Document

    row = Document(
        id=uuid.uuid4(),
        owner_id=uuid.UUID(owner_id),
        name="invoice.pdf",
        file_type="pdf",
        size_bytes=4096,
        checksum_sha256=uuid.uuid4().hex,
        storage_path=f"documents/{uuid.uuid4().hex}.pdf",
        status=status,
    )
    db_session.add(row)
    db_session.commit()
    return row


def _make_running_training_job(db_session):
    from app.models.job import Job

    job = Job(kind="training", queue="gpu", status="running")
    db_session.add(job)
    db_session.commit()
    return job


class TestConversations:
    def test_create_and_list(self, client, db_session):
        token, _ = _register(client, db_session)
        resp = client.post("/api/v1/conversations", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 201
        conv_id = resp.json()["id"]
        assert resp.json()["messages"] == []

        resp2 = client.get("/api/v1/conversations", headers={"Authorization": f"Bearer {token}"})
        assert resp2.status_code == 200
        assert any(c["id"] == conv_id for c in resp2.json())

    def test_list_includes_real_message_count(self, client, db_session):
        """Regression test for a real bug found live during the Phase 2.10 regression pass: the
        Chat History screen showed "0 messages" for every conversation except whichever one
        happened to already be loaded in memory, because the list endpoint previously carried no
        message count at all and the frontend read it off the (lazily-populated) messages array."""
        token, user_id = _register(client, db_session)
        base_model = _make_base_model(db_session, display_id="chat-count-model")

        conv_resp = client.post("/api/v1/conversations", headers={"Authorization": f"Bearer {token}"})
        conv_id = conv_resp.json()["id"]
        assert conv_resp.json()["messageCount"] == 0

        client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            headers={"Authorization": f"Bearer {token}"},
            json={"content": "hello", "modelId": base_model.display_id},
        )

        empty_conv = client.post("/api/v1/conversations", headers={"Authorization": f"Bearer {token}"})
        empty_conv_id = empty_conv.json()["id"]

        listing = client.get("/api/v1/conversations", headers={"Authorization": f"Bearer {token}"}).json()
        by_id = {c["id"]: c for c in listing}
        assert by_id[conv_id]["messageCount"] == 1
        assert by_id[empty_conv_id]["messageCount"] == 0

    def test_get_conversation_requires_ownership(self, client, db_session):
        token_a, _ = _register(client, db_session)
        token_b, _ = _register(client, db_session)
        conv_id = client.post("/api/v1/conversations", headers={"Authorization": f"Bearer {token_a}"}).json()["id"]
        resp = client.get(f"/api/v1/conversations/{conv_id}", headers={"Authorization": f"Bearer {token_b}"})
        assert resp.status_code == 404


class TestSendMessage:
    def test_send_message_gpu_idle_uses_gpu_queue(self, client, db_session):
        token, _ = _register(client, db_session)
        base = _make_base_model(db_session)
        conv_id = client.post("/api/v1/conversations", headers={"Authorization": f"Bearer {token}"}).json()["id"]

        resp = client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            headers={"Authorization": f"Bearer {token}"},
            json={"content": "Hello", "modelId": base.display_id},
        )
        assert resp.status_code == 202, resp.text
        assert resp.json()["conversation"]["title"] == "Hello"
        assert len(resp.json()["conversation"]["messages"]) == 1

        from app.models.job import Job

        job = db_session.query(Job).filter(Job.kind == "chat_inference").first()
        assert job is not None
        assert job.queue == "gpu"

    def test_send_message_gpu_busy_sub4b_uses_cpu_inference_queue(self, client, db_session):
        token, _ = _register(client, db_session)
        base = _make_base_model(db_session, parameter_count="1.5B")
        _make_running_training_job(db_session)
        conv_id = client.post("/api/v1/conversations", headers={"Authorization": f"Bearer {token}"}).json()["id"]

        resp = client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            headers={"Authorization": f"Bearer {token}"},
            json={"content": "Hello", "modelId": base.display_id},
        )
        assert resp.status_code == 202, resp.text

        from app.models.job import Job

        job = db_session.query(Job).filter(Job.kind == "chat_inference").first()
        assert job.queue == "cpu-inference"

    def test_send_message_gpu_busy_large_model_still_queues_on_gpu(self, client, db_session):
        token, _ = _register(client, db_session)
        base = _make_base_model(db_session, parameter_count="7B")
        _make_running_training_job(db_session)
        conv_id = client.post("/api/v1/conversations", headers={"Authorization": f"Bearer {token}"}).json()["id"]

        resp = client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            headers={"Authorization": f"Bearer {token}"},
            json={"content": "Hello", "modelId": base.display_id},
        )
        assert resp.status_code == 202, resp.text

        from app.models.job import Job

        job = db_session.query(Job).filter(Job.kind == "chat_inference").first()
        assert job.queue == "gpu"

    def test_send_message_gpu_busy_unparseable_param_count_stays_on_gpu(self, client, db_session):
        token, _ = _register(client, db_session)
        base = _make_base_model(db_session, parameter_count="unknown")
        _make_running_training_job(db_session)
        conv_id = client.post("/api/v1/conversations", headers={"Authorization": f"Bearer {token}"}).json()["id"]

        resp = client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            headers={"Authorization": f"Bearer {token}"},
            json={"content": "Hello", "modelId": base.display_id},
        )
        assert resp.status_code == 202, resp.text

        from app.models.job import Job

        job = db_session.query(Job).filter(Job.kind == "chat_inference").first()
        assert job.queue == "gpu"

    def test_send_message_with_unready_document_rejected(self, client, db_session):
        token, user_id = _register(client, db_session)
        base = _make_base_model(db_session)
        doc = _make_document(db_session, user_id, status="processing")
        conv_id = client.post("/api/v1/conversations", headers={"Authorization": f"Bearer {token}"}).json()["id"]

        resp = client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            headers={"Authorization": f"Bearer {token}"},
            json={"content": "Summarize this", "modelId": base.display_id, "documentId": str(doc.id)},
        )
        assert resp.status_code == 422

    def test_send_message_with_ready_document_accepted(self, client, db_session):
        token, user_id = _register(client, db_session)
        base = _make_base_model(db_session)
        doc = _make_document(db_session, user_id, status="processed")
        conv_id = client.post("/api/v1/conversations", headers={"Authorization": f"Bearer {token}"}).json()["id"]

        resp = client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            headers={"Authorization": f"Bearer {token}"},
            json={"content": "Summarize this", "modelId": base.display_id, "documentId": str(doc.id)},
        )
        assert resp.status_code == 202, resp.text
        user_message = resp.json()["conversation"]["messages"][0]
        assert user_message["document"]["name"] == "invoice.pdf"

    def test_send_message_unknown_model_rejected(self, client, db_session):
        token, _ = _register(client, db_session)
        conv_id = client.post("/api/v1/conversations", headers={"Authorization": f"Bearer {token}"}).json()["id"]
        resp = client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            headers={"Authorization": f"Bearer {token}"},
            json={"content": "Hello", "modelId": "does-not-exist"},
        )
        assert resp.status_code == 422
