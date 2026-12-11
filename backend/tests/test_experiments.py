import uuid
from unittest.mock import patch

from tests.conftest import unique_email
from tests.helpers import promote_to_admin


def _register(client, db_session, admin=False):
    email = unique_email()
    resp = client.post(
        "/api/v1/auth/register", json={"email": email, "password": "correct-password-1", "name": "User"}
    )
    token = resp.json()["accessToken"]
    if admin:
        promote_to_admin(db_session, email)
        resp2 = client.post("/api/v1/auth/login", json={"email": email, "password": "correct-password-1"})
        token = resp2.json()["accessToken"]
    return token


def _make_base_model(db_session, parameter_count="1.5B"):
    from app.models.base_model import BaseModelEntity

    row = BaseModelEntity(
        id=uuid.uuid4(),
        display_id=f"base-{uuid.uuid4().hex[:8]}",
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


def _make_dataset(db_session, validation_status="valid", sample_count=3):
    from app.models.dataset import Dataset

    row = Dataset(
        id=uuid.uuid4(),
        name=f"ds-{uuid.uuid4().hex[:8]}",
        type="instruction",
        format="jsonl",
        validation_status=validation_status,
        sample_count=sample_count,
        size_bytes=1024,
        checksum_sha256=uuid.uuid4().hex,
        storage_path=f"/data/storage/datasets/{uuid.uuid4().hex}.jsonl",
        original_filename="dataset.jsonl",
        created_by=uuid.uuid4(),
    )
    db_session.add(row)
    db_session.commit()
    return row


def _draft(base, dataset, **overrides):
    body = {
        "name": "test-experiment",
        "description": "",
        "baseModelId": base.display_id,
        "objective": "sft",
        "adaptationMethod": "qlora",
        "taskType": "extraction-json",
        "datasetId": str(dataset.id),
        "hyperparameters": {
            "learningRate": 0.0002,
            "epochs": 1,
            "batchSize": 1,
            "loraRank": 8,
            "loraAlpha": 16,
            "loraDropout": 0.05,
            "quantizationBits": 4,
            "warmupRatio": 0.03,
            "maxSeqLength": 64,
        },
        "seed": 42,
    }
    body.update(overrides)
    return body


class TestFinetuningMethods:
    def test_qlora_lora_full_implemented(self, client, db_session):
        token = _register(client, db_session)
        resp = client.get("/api/v1/finetuning/methods", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 200
        methods = {m["id"]: m["implemented"] for m in resp.json()}
        assert methods["qlora"] is True
        assert methods["lora"] is True
        assert methods["full"] is True
        assert methods["dora"] is False
        assert methods["rslora"] is False


@patch("app.services.experiment_service.mlflow_client.start_run", return_value="fake-run-id")
@patch("app.services.experiment_service.mlflow_client.log_params", return_value=None)
class TestLaunchExperiment:
    def test_requires_admin(self, _mock_params, _mock_start, client, db_session):
        token = _register(client, db_session, admin=False)
        base = _make_base_model(db_session)
        dataset = _make_dataset(db_session)
        resp = client.post(
            "/api/v1/experiments", headers={"Authorization": f"Bearer {token}"}, json=_draft(base, dataset)
        )
        assert resp.status_code == 403

    def test_launch_qlora_sft_succeeds(self, _mock_params, _mock_start, client, db_session):
        token = _register(client, db_session, admin=True)
        base = _make_base_model(db_session)
        dataset = _make_dataset(db_session)
        resp = client.post(
            "/api/v1/experiments", headers={"Authorization": f"Bearer {token}"}, json=_draft(base, dataset)
        )
        assert resp.status_code == 202, resp.text
        body = resp.json()
        assert body["status"] == "queued"
        assert body["id"].startswith("EXP-")
        assert body["mlflowRunId"] == "fake-run-id"

        from app.models.job import Job
        from app.models.outbox import Outbox

        job = db_session.query(Job).filter(Job.kind == "training").first()
        assert job is not None
        assert job.queue == "gpu"
        outbox_row = db_session.query(Outbox).filter(Outbox.job_id == job.id).first()
        assert outbox_row is not None
        assert outbox_row.dispatched is False

    def test_unimplemented_method_rejected(self, _mock_params, _mock_start, client, db_session):
        token = _register(client, db_session, admin=True)
        base = _make_base_model(db_session)
        dataset = _make_dataset(db_session)
        resp = client.post(
            "/api/v1/experiments",
            headers={"Authorization": f"Bearer {token}"},
            json=_draft(base, dataset, adaptationMethod="dora"),
        )
        assert resp.status_code == 422

    def test_launch_lora_sft_succeeds(self, _mock_params, _mock_start, client, db_session):
        token = _register(client, db_session, admin=True)
        base = _make_base_model(db_session)
        dataset = _make_dataset(db_session)
        resp = client.post(
            "/api/v1/experiments",
            headers={"Authorization": f"Bearer {token}"},
            json=_draft(base, dataset, adaptationMethod="lora"),
        )
        assert resp.status_code == 202, resp.text
        assert resp.json()["status"] == "queued"

    def test_launch_full_rejected_by_vram_without_measurement(self, _mock_params, _mock_start, client, db_session):
        # "full" is implemented, but for a base model/pairing with no Stage-5 measurement the
        # static (deliberately conservative) §7.3 estimate for full fine-tuning on this tier is
        # 32GB -- correctly exceeds this card's ~16GB, so launch must be rejected, not attempted.
        token = _register(client, db_session, admin=True)
        base = _make_base_model(db_session)
        dataset = _make_dataset(db_session)
        resp = client.post(
            "/api/v1/experiments",
            headers={"Authorization": f"Bearer {token}"},
            json=_draft(base, dataset, adaptationMethod="full"),
        )
        assert resp.status_code == 422, resp.text

    def test_launch_full_succeeds_once_measured(self, _mock_params, _mock_start, client, db_session, monkeypatch):
        # Once a pairing has a real Stage-5 measurement, the measured (not static) figure gates
        # launch -- confirming the same preference logic test_experiment_estimate.py already
        # covers for the estimate endpoint also governs the real launch path.
        import app.ml.hardware as hardware

        base = _make_base_model(db_session)
        monkeypatch.setattr(
            hardware, "get_measured_vram_gb", lambda base_model_id, method: 6.0 if method == "full" else None
        )
        token = _register(client, db_session, admin=True)
        dataset = _make_dataset(db_session)
        resp = client.post(
            "/api/v1/experiments",
            headers={"Authorization": f"Bearer {token}"},
            json=_draft(base, dataset, adaptationMethod="full"),
        )
        assert resp.status_code == 202, resp.text
        assert resp.json()["status"] == "queued"

    def test_dataset_not_valid_rejected(self, _mock_params, _mock_start, client, db_session):
        token = _register(client, db_session, admin=True)
        base = _make_base_model(db_session)
        dataset = _make_dataset(db_session, validation_status="processing")
        resp = client.post(
            "/api/v1/experiments", headers={"Authorization": f"Bearer {token}"}, json=_draft(base, dataset)
        )
        assert resp.status_code == 422

    def test_unparseable_parameter_count_rejected(self, _mock_params, _mock_start, client, db_session):
        token = _register(client, db_session, admin=True)
        base = _make_base_model(db_session, parameter_count="unknown")
        dataset = _make_dataset(db_session)
        resp = client.post(
            "/api/v1/experiments", headers={"Authorization": f"Bearer {token}"}, json=_draft(base, dataset)
        )
        assert resp.status_code == 422

    def test_unknown_base_model_404(self, _mock_params, _mock_start, client, db_session):
        token = _register(client, db_session, admin=True)
        dataset = _make_dataset(db_session)
        resp = client.post(
            "/api/v1/experiments",
            headers={"Authorization": f"Bearer {token}"},
            json=_draft(type("X", (), {"display_id": "does-not-exist"})(), dataset),
        )
        assert resp.status_code == 404

    def test_unknown_dataset_404(self, _mock_params, _mock_start, client, db_session):
        token = _register(client, db_session, admin=True)
        base = _make_base_model(db_session)
        resp = client.post(
            "/api/v1/experiments",
            headers={"Authorization": f"Bearer {token}"},
            json=_draft(base, type("X", (), {"id": uuid.uuid4()})()),
        )
        assert resp.status_code == 404


@patch("app.services.experiment_service.mlflow_client.start_run", return_value="fake-run-id")
@patch("app.services.experiment_service.mlflow_client.log_params", return_value=None)
class TestCancelExperiment:
    def test_cancel_queued_experiment(self, _mock_params, _mock_start, client, db_session):
        token = _register(client, db_session, admin=True)
        base = _make_base_model(db_session)
        dataset = _make_dataset(db_session)
        launch = client.post(
            "/api/v1/experiments", headers={"Authorization": f"Bearer {token}"}, json=_draft(base, dataset)
        )
        exp_id = launch.json()["id"]
        resp = client.post(f"/api/v1/experiments/{exp_id}/cancel", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 200
        assert resp.json()["status"] == "cancelled"

    def test_cancel_nonexistent_404(self, _mock_params, _mock_start, client, db_session):
        token = _register(client, db_session, admin=True)
        resp = client.post("/api/v1/experiments/EXP-999/cancel", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 404

    def test_cancel_completed_experiment_409(self, _mock_params, _mock_start, client, db_session):
        token = _register(client, db_session, admin=True)
        base = _make_base_model(db_session)
        dataset = _make_dataset(db_session)
        launch = client.post(
            "/api/v1/experiments", headers={"Authorization": f"Bearer {token}"}, json=_draft(base, dataset)
        )
        exp_id = launch.json()["id"]

        from app.models.experiment import Experiment

        row = db_session.query(Experiment).filter(Experiment.display_id == exp_id).first()
        row.status = "completed"
        db_session.commit()

        resp = client.post(f"/api/v1/experiments/{exp_id}/cancel", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 409


@patch("app.services.experiment_service.mlflow_client.start_run", return_value="fake-run-id")
@patch("app.services.experiment_service.mlflow_client.log_params", return_value=None)
class TestListAndGetExperiments:
    def test_list_and_get(self, _mock_params, _mock_start, client, db_session):
        token = _register(client, db_session, admin=True)
        base = _make_base_model(db_session)
        dataset = _make_dataset(db_session)
        launch = client.post(
            "/api/v1/experiments", headers={"Authorization": f"Bearer {token}"}, json=_draft(base, dataset)
        )
        exp_id = launch.json()["id"]

        list_resp = client.get("/api/v1/experiments", headers={"Authorization": f"Bearer {token}"})
        assert list_resp.status_code == 200
        assert any(e["id"] == exp_id for e in list_resp.json())

        get_resp = client.get(f"/api/v1/experiments/{exp_id}", headers={"Authorization": f"Bearer {token}"})
        assert get_resp.status_code == 200
        assert get_resp.json()["name"] == "test-experiment"
        assert get_resp.json()["lossHistory"] == []
