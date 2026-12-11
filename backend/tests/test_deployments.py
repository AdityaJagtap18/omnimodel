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


def _make_base_model(db_session):
    from app.models.base_model import BaseModelEntity

    row = BaseModelEntity(
        id=uuid.uuid4(),
        display_id=f"base-{uuid.uuid4().hex[:8]}",
        name="Test Base Model",
        family="test-family",
        parameter_count="7B",
        source="local",
        source_ref="/models/test",
        context_window=4096,
    )
    db_session.add(row)
    db_session.commit()
    return row


def _make_trained_model(db_session, base_model_id, name="Trained A", status="ready"):
    from app.models.trained_model import TrainedModel

    row = TrainedModel(
        id=uuid.uuid4(),
        display_id=f"trained-{uuid.uuid4().hex[:8]}",
        name=name,
        base_model_id=base_model_id,
        adaptation_method="lora",
        objective="sft",
        task_type="text-generation",
        status=status,
    )
    db_session.add(row)
    db_session.commit()
    return row


def test_deploying_a_model_marks_it_deployed_and_demotes_previous(client, db_session):
    token = _register_admin(client, db_session)
    base = _make_base_model(db_session)
    model_a = _make_trained_model(db_session, base.id, "A", status="deployed")
    model_b = _make_trained_model(db_session, base.id, "B", status="ready")

    resp = client.post(f"/api/v1/models/trained/{model_b.display_id}/deploy", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    assert resp.json()["status"] == "deployed"

    db_session.refresh(model_a)
    db_session.refresh(model_b)
    assert model_a.status == "ready"
    assert model_b.status == "deployed"


def test_deploying_writes_exactly_one_audit_row_with_before_after(client, db_session):
    token = _register_admin(client, db_session)
    base = _make_base_model(db_session)
    model_a = _make_trained_model(db_session, base.id, "A", status="deployed")
    model_b = _make_trained_model(db_session, base.id, "B", status="ready")

    client.post(f"/api/v1/models/trained/{model_b.display_id}/deploy", headers={"Authorization": f"Bearer {token}"})

    from app.models.audit_log import AuditLog

    rows = db_session.query(AuditLog).filter(AuditLog.action == "model.deployed").all()
    assert len(rows) == 1
    assert rows[0].audit_metadata["from_model_id"] == str(model_a.id)
    assert rows[0].audit_metadata["to_model_id"] == str(model_b.id)


def test_rollback_restores_the_previously_deployed_model(client, db_session):
    token = _register_admin(client, db_session)
    base = _make_base_model(db_session)
    model_a = _make_trained_model(db_session, base.id, "A", status="deployed")
    model_b = _make_trained_model(db_session, base.id, "B", status="ready")

    client.post(f"/api/v1/models/trained/{model_b.display_id}/deploy", headers={"Authorization": f"Bearer {token}"})

    rollback = client.post("/api/v1/models/deployments/rollback", headers={"Authorization": f"Bearer {token}"})
    assert rollback.status_code == 200
    assert rollback.json()["id"] == model_a.display_id
    assert rollback.json()["status"] == "deployed"

    db_session.refresh(model_a)
    db_session.refresh(model_b)
    assert model_a.status == "deployed"
    assert model_b.status == "ready"


def test_rollback_with_no_prior_deployment_returns_409(client, db_session):
    token = _register_admin(client, db_session)
    base = _make_base_model(db_session)
    _make_trained_model(db_session, base.id, "First Ever Deploy", status="ready")

    model = _make_trained_model(db_session, base.id, "Only Deploy", status="ready")
    client.post(f"/api/v1/models/trained/{model.display_id}/deploy", headers={"Authorization": f"Bearer {token}"})

    resp = client.post("/api/v1/models/deployments/rollback", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 409


def test_non_admin_cannot_deploy_or_rollback(client, db_session):
    email = unique_email()
    reg = client.post(
        "/api/v1/auth/register", json={"email": email, "password": "correct-password-1", "name": "User"}
    )
    token = reg.json()["accessToken"]
    base = _make_base_model(db_session)
    model = _make_trained_model(db_session, base.id)

    deploy_resp = client.post(f"/api/v1/models/trained/{model.display_id}/deploy", headers={"Authorization": f"Bearer {token}"})
    assert deploy_resp.status_code == 403
    rollback_resp = client.post("/api/v1/models/deployments/rollback", headers={"Authorization": f"Bearer {token}"})
    assert rollback_resp.status_code == 403


def test_cannot_deploy_a_retired_model(client, db_session):
    token = _register_admin(client, db_session)
    base = _make_base_model(db_session)
    model = _make_trained_model(db_session, base.id, status="retired")

    resp = client.post(f"/api/v1/models/trained/{model.display_id}/deploy", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 422
