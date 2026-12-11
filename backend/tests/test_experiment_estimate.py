import uuid

import pytest

from app.ml import hardware
from tests.conftest import unique_email


def _register(client):
    email = unique_email()
    resp = client.post(
        "/api/v1/auth/register", json={"email": email, "password": "correct-password-1", "name": "User"}
    )
    return resp.json()["accessToken"]


def _make_base_model(db_session, parameter_count="7B"):
    from app.models.base_model import BaseModelEntity

    row = BaseModelEntity(
        id=uuid.uuid4(),
        display_id=f"base-{uuid.uuid4().hex[:8]}",
        name="Test Base Model",
        family="test-family",
        parameter_count=parameter_count,
        source="local",
        source_ref="/models/test",
        context_window=4096,
    )
    db_session.add(row)
    db_session.commit()
    return row


def _make_dataset(db_session, sample_count=2000):
    from app.models.dataset import Dataset

    row = Dataset(
        id=uuid.uuid4(),
        name=f"ds-{uuid.uuid4().hex[:8]}",
        type="instruction",
        format="jsonl",
        validation_status="valid",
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


class TestEstimatorUnit:
    def test_parse_parameter_count(self):
        assert hardware.parse_parameter_count_billions("7B") == 7.0
        assert hardware.parse_parameter_count_billions("3.8B") == 3.8

    def test_parse_parameter_count_rejects_bad_format(self):
        with pytest.raises(ValueError):
            hardware.parse_parameter_count_billions("huge")

    def test_full_finetune_on_7b_is_not_gpu_compatible(self):
        estimate = hardware.estimate_resources(
            parameter_count="7B", adaptation_method="full", sample_count=1000, epochs=3
        )
        assert estimate.gpu_compatible is False
        assert estimate.basis == "estimated"

    def test_qlora_on_7b_is_gpu_compatible(self):
        estimate = hardware.estimate_resources(
            parameter_count="7B", adaptation_method="qlora", sample_count=1000, epochs=3
        )
        assert estimate.gpu_compatible is True

    def test_rejects_unknown_adaptation_method(self):
        with pytest.raises(ValueError):
            hardware.estimate_resources(
                parameter_count="7B", adaptation_method="made-up", sample_count=1000, epochs=3
            )

    def test_zero_samples_notes_no_dataset_selected(self):
        estimate = hardware.estimate_resources(
            parameter_count="7B", adaptation_method="qlora", sample_count=None, epochs=3
        )
        assert estimate.estimated_duration_minutes == 0
        assert any("No dataset selected" in n for n in estimate.notes)

    def test_no_base_model_id_stays_estimated(self):
        estimate = hardware.estimate_resources(
            parameter_count="1.5B", adaptation_method="qlora", sample_count=100, epochs=1
        )
        assert estimate.basis == "estimated"

    def test_measured_vram_preferred_when_present(self, monkeypatch):
        monkeypatch.setattr(hardware, "_load_measured_vram", lambda: {("qwen2.5-1.5b-instruct", "qlora"): 1.16})
        estimate = hardware.estimate_resources(
            parameter_count="1.5B",
            adaptation_method="qlora",
            sample_count=3,
            epochs=1,
            base_model_id="qwen2.5-1.5b-instruct",
        )
        assert estimate.basis == "measured"
        assert estimate.estimated_vram_gb == 1.16
        assert any("measured on this hardware" in n for n in estimate.notes)

    def test_unmeasured_pairing_falls_back_to_static_table(self, monkeypatch):
        monkeypatch.setattr(hardware, "_load_measured_vram", lambda: {("qwen2.5-1.5b-instruct", "qlora"): 1.16})
        estimate = hardware.estimate_resources(
            parameter_count="7B", adaptation_method="qlora", sample_count=3, epochs=1, base_model_id="some-other-model"
        )
        assert estimate.basis == "estimated"


class TestEstimateEndpoint:
    def test_requires_auth(self, client):
        resp = client.post("/api/v1/experiments/estimate", json={"baseModelId": "x", "adaptationMethod": "qlora"})
        assert resp.status_code == 401

    def test_estimate_for_real_base_model(self, client, db_session):
        token = _register(client)
        base = _make_base_model(db_session, parameter_count="7B")
        dataset = _make_dataset(db_session, sample_count=1000)
        resp = client.post(
            "/api/v1/experiments/estimate",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "baseModelId": base.display_id,
                "adaptationMethod": "qlora",
                "datasetId": str(dataset.id),
                "epochs": 3,
            },
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["basis"] == "estimated"
        assert body["gpuCompatible"] is True
        assert body["estimatedDurationMinutes"] > 0
        assert any("static per-method VRAM table" in n for n in body["notes"])

    def test_full_finetune_oversized_on_7b_flags_incompatible(self, client, db_session):
        token = _register(client)
        base = _make_base_model(db_session, parameter_count="7B")
        resp = client.post(
            "/api/v1/experiments/estimate",
            headers={"Authorization": f"Bearer {token}"},
            json={"baseModelId": base.display_id, "adaptationMethod": "full"},
        )
        assert resp.status_code == 200
        assert resp.json()["gpuCompatible"] is False

    def test_unknown_base_model_404(self, client, db_session):
        token = _register(client)
        resp = client.post(
            "/api/v1/experiments/estimate",
            headers={"Authorization": f"Bearer {token}"},
            json={"baseModelId": "does-not-exist", "adaptationMethod": "qlora"},
        )
        assert resp.status_code == 404

    def test_deleted_dataset_treated_as_no_dataset(self, client, db_session):
        token = _register(client)
        base = _make_base_model(db_session, parameter_count="7B")
        dataset = _make_dataset(db_session, sample_count=5000)
        from datetime import datetime, timezone

        dataset.deleted_at = datetime.now(timezone.utc)
        db_session.commit()
        resp = client.post(
            "/api/v1/experiments/estimate",
            headers={"Authorization": f"Bearer {token}"},
            json={"baseModelId": base.display_id, "adaptationMethod": "qlora", "datasetId": str(dataset.id)},
        )
        assert resp.status_code == 200
        assert resp.json()["estimatedDurationMinutes"] == 0
