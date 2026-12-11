import uuid

from tests.conftest import unique_email


def _register(client):
    email = unique_email()
    resp = client.post(
        "/api/v1/auth/register", json={"email": email, "password": "correct-password-1", "name": "User"}
    )
    return resp.json()["accessToken"] if "accessToken" in resp.json() else resp.json()["access_token"]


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


def _make_trained_model(db_session, base):
    from app.models.trained_model import TrainedModel

    row = TrainedModel(
        id=uuid.uuid4(),
        display_id=f"trained-{uuid.uuid4().hex[:8]}",
        name="Test Trained Model",
        base_model_id=base.id,
        adaptation_method="qlora",
        objective="sft",
        task_type="extraction-json",
        artifact_path=f"models/adapters/{uuid.uuid4()}/v1",
        version_label="v1",
        status="ready",
    )
    db_session.add(row)
    db_session.commit()
    return row


class TestCompare:
    def test_run_compare_enqueues_job(self, client, db_session):
        token = _register(client)
        base = _make_base_model(db_session)
        trained = _make_trained_model(db_session, base)

        resp = client.post(
            "/api/v1/compare",
            headers={"Authorization": f"Bearer {token}"},
            json={"prompt": "Extract the invoice number.", "baseModelId": base.display_id, "trainedModelId": trained.display_id},
        )
        assert resp.status_code == 202, resp.text
        assert resp.json()["status"] == "queued"

        from app.models.job import Job

        job = db_session.query(Job).filter(Job.kind == "compare_inference").first()
        assert job is not None
        assert job.queue == "gpu"

    def test_run_compare_unknown_base_model_rejected(self, client, db_session):
        token = _register(client)
        base = _make_base_model(db_session)
        trained = _make_trained_model(db_session, base)

        resp = client.post(
            "/api/v1/compare",
            headers={"Authorization": f"Bearer {token}"},
            json={"prompt": "Extract.", "baseModelId": "does-not-exist", "trainedModelId": trained.display_id},
        )
        assert resp.status_code == 422

    def test_run_compare_gpu_busy_sub4b_uses_cpu_inference_queue(self, client, db_session):
        from app.models.job import Job

        token = _register(client)
        base = _make_base_model(db_session, parameter_count="1.5B")
        trained = _make_trained_model(db_session, base)
        db_session.add(Job(kind="training", queue="gpu", status="running"))
        db_session.commit()

        resp = client.post(
            "/api/v1/compare",
            headers={"Authorization": f"Bearer {token}"},
            json={"prompt": "Extract.", "baseModelId": base.display_id, "trainedModelId": trained.display_id},
        )
        assert resp.status_code == 202, resp.text

        job = db_session.query(Job).filter(Job.kind == "compare_inference").first()
        assert job.queue == "cpu-inference"
