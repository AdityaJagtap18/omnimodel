import uuid

from tests.conftest import unique_email
from tests.helpers import promote_to_admin


def _register_admin(client, db_session):
    email = unique_email()
    resp = client.post(
        "/api/v1/auth/register", json={"email": email, "password": "correct-password-1", "name": "Admin"}
    )
    promote_to_admin(db_session, email)
    return resp.json()["accessToken"]


def test_overview_starts_at_zero(client, db_session):
    admin_token = _register_admin(client, db_session)
    resp = client.get("/api/v1/dashboard/overview", headers={"Authorization": f"Bearer {admin_token}"})
    assert resp.status_code == 200
    body = resp.json()
    assert body == {
        "registeredModels": 0,
        "datasets": 0,
        "trainingJobsRunning": 0,
        "deployedModels": 0,
        "recentExperiments": [],
    }


def test_overview_reflects_real_counts(client, db_session):
    admin_token = _register_admin(client, db_session)

    create_resp = client.post(
        "/api/v1/models/base",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"sourceRef": "Qwen/Qwen2.5-1.5B-Instruct", "source": "huggingface"},
    )
    job_id = create_resp.json()["jobId"]
    from app.workers.jobs.model_registration_stub import run_model_registration

    run_model_registration(job_id, {"source_ref": "Qwen/Qwen2.5-1.5B-Instruct", "source": "huggingface"})

    resp = client.get("/api/v1/dashboard/overview", headers={"Authorization": f"Bearer {admin_token}"})
    assert resp.status_code == 200
    assert resp.json()["registeredModels"] == 1
    assert resp.json()["deployedModels"] == 0


def test_overview_lists_recent_experiments(client, db_session):
    from app.models.base_model import BaseModelEntity
    from app.models.dataset import Dataset
    from app.models.experiment import Experiment

    admin_token = _register_admin(client, db_session)

    base_model = BaseModelEntity(
        display_id="test-base-model",
        name="Test Base Model",
        family="qwen2",
        parameter_count="1.5B",
        source="huggingface",
        source_ref="Qwen/Qwen2.5-1.5B-Instruct",
    )
    dataset = Dataset(
        name=f"test-dataset-{uuid.uuid4()}",
        type="instruction",
        validation_status="valid",
        size_bytes=100,
        checksum_sha256="0" * 64,
        storage_path="/tmp/test.jsonl",
        original_filename="test.jsonl",
        created_by=uuid.uuid4(),
    )
    db_session.add_all([base_model, dataset])
    db_session.commit()

    experiment = Experiment(
        display_id="EXP-TEST-001",
        name="Test Experiment",
        base_model_id=base_model.id,
        dataset_id=dataset.id,
        objective="sft",
        adaptation_method="qlora",
        task_type="text-generation",
        hyperparameters={},
        status="completed",
        final_train_loss=0.42,
    )
    db_session.add(experiment)
    db_session.commit()

    resp = client.get("/api/v1/dashboard/overview", headers={"Authorization": f"Bearer {admin_token}"})
    assert resp.status_code == 200
    recent = resp.json()["recentExperiments"]
    assert len(recent) == 1
    assert recent[0]["displayId"] == "EXP-TEST-001"
    assert recent[0]["adaptationMethod"] == "qlora"
    assert recent[0]["status"] == "completed"
    assert recent[0]["finalTrainLoss"] == 0.42


def test_inference_stats_reflects_real_messages(client, db_session):
    from app.models.conversation import Conversation, Message

    admin_token = _register_admin(client, db_session)

    zero_resp = client.get("/api/v1/dashboard/inference-stats", headers={"Authorization": f"Bearer {admin_token}"})
    assert zero_resp.status_code == 200
    assert zero_resp.json() == {
        "totalRequests": 0,
        "avgLatencyMs": None,
        "avgTokenCount": None,
        "recent": [],
    }

    # Build a real conversation owned by a real user directly, since this endpoint aggregates
    # across all users (admin-only platform telemetry), not a single owner's data.
    user_resp = client.post(
        "/api/v1/auth/register",
        json={"email": unique_email(), "password": "correct-password-1", "name": "U"},
    )
    user_id = user_resp.json()["user"]["id"]
    conv = Conversation(user_id=uuid.UUID(user_id))
    db_session.add(conv)
    db_session.commit()

    user_msg = Message(conversation_id=conv.id, role="user", content="hi")
    assistant_msg = Message(
        conversation_id=conv.id,
        role="assistant",
        content="hello back",
        model_id="test-model",
        latency_ms=1200.0,
        token_count=5,
    )
    db_session.add_all([user_msg, assistant_msg])
    db_session.commit()

    resp = client.get("/api/v1/dashboard/inference-stats", headers={"Authorization": f"Bearer {admin_token}"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["totalRequests"] == 1
    assert body["avgLatencyMs"] == 1200.0
    assert body["avgTokenCount"] == 5.0
    assert len(body["recent"]) == 1
    assert body["recent"][0]["modelId"] == "test-model"


def test_overview_requires_admin(client, db_session):
    email = unique_email()
    resp = client.post(
        "/api/v1/auth/register", json={"email": email, "password": "correct-password-1", "name": "User"}
    )
    token = resp.json()["accessToken"]
    resp = client.get("/api/v1/dashboard/overview", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 403
