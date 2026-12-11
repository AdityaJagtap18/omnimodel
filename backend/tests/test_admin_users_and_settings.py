from tests.conftest import unique_email
from tests.helpers import promote_to_admin


def _register_admin(client, db_session):
    email = unique_email()
    resp = client.post(
        "/api/v1/auth/register", json={"email": email, "password": "correct-password-1", "name": "Admin"}
    )
    promote_to_admin(db_session, email)
    return resp.json()["accessToken"]


def _register_user(client):
    email = unique_email()
    resp = client.post(
        "/api/v1/auth/register", json={"email": email, "password": "correct-password-1", "name": "User"}
    )
    return resp.json()["accessToken"], email


def test_non_admin_cannot_list_users(client, db_session):
    token, _ = _register_user(client)
    resp = client.get("/api/v1/admin/users", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 403


def test_admin_can_invite_and_list_users(client, db_session):
    token = _register_admin(client, db_session)
    invite_email = unique_email()
    resp = client.post(
        "/api/v1/admin/users/invite",
        headers={"Authorization": f"Bearer {token}"},
        json={"email": invite_email, "name": "New Teammate"},
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["status"] == "invited"
    assert body["role"] == "user"

    listing = client.get("/api/v1/admin/users", headers={"Authorization": f"Bearer {token}"})
    emails = [u["email"] for u in listing.json()]
    assert invite_email in emails


def test_invited_user_cannot_log_in_yet(client, db_session):
    token = _register_admin(client, db_session)
    invite_email = unique_email()
    client.post(
        "/api/v1/admin/users/invite",
        headers={"Authorization": f"Bearer {token}"},
        json={"email": invite_email, "name": "New Teammate"},
    )
    login = client.post("/api/v1/auth/login", json={"email": invite_email, "password": "anything-at-all-123"})
    assert login.status_code == 401


def test_duplicate_invite_rejected(client, db_session):
    token = _register_admin(client, db_session)
    invite_email = unique_email()
    client.post(
        "/api/v1/admin/users/invite",
        headers={"Authorization": f"Bearer {token}"},
        json={"email": invite_email, "name": "First"},
    )
    second = client.post(
        "/api/v1/admin/users/invite",
        headers={"Authorization": f"Bearer {token}"},
        json={"email": invite_email, "name": "Second"},
    )
    assert second.status_code == 409


def test_deactivating_user_blocks_login_and_writes_one_audit_row(client, db_session):
    admin_token = _register_admin(client, db_session)
    user_token, user_email = _register_user(client)

    from app.models.audit_log import AuditLog
    from app.models.user import User

    target = db_session.query(User).filter(User.email == user_email).one()

    before_count = db_session.query(AuditLog).filter(
        AuditLog.action == "user.deactivated", AuditLog.entity_id == str(target.id)
    ).count()
    assert before_count == 0

    resp = client.delete(f"/api/v1/admin/users/{target.id}", headers={"Authorization": f"Bearer {admin_token}"})
    assert resp.status_code == 204

    login = client.post("/api/v1/auth/login", json={"email": user_email, "password": "correct-password-1"})
    assert login.status_code == 401

    rows = db_session.query(AuditLog).filter(
        AuditLog.action == "user.deactivated", AuditLog.entity_id == str(target.id)
    ).all()
    assert len(rows) == 1
    assert rows[0].audit_metadata["before_status"] == "active"
    assert rows[0].audit_metadata["after_status"] == "deactivated"
    assert str(rows[0].actor_user_id) is not None


def test_deactivate_nonexistent_user_returns_404(client, db_session):
    token = _register_admin(client, db_session)
    resp = client.delete(
        "/api/v1/admin/users/00000000-0000-0000-0000-000000000000",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 404


def test_non_admin_cannot_read_or_write_settings(client, db_session):
    token, _ = _register_user(client)
    get_resp = client.get("/api/v1/admin/settings", headers={"Authorization": f"Bearer {token}"})
    assert get_resp.status_code == 403
    put_resp = client.put(
        "/api/v1/admin/settings",
        headers={"Authorization": f"Bearer {token}"},
        json={"platformName": "x", "mlflowTrackingUrl": "http://x", "gpuAccelerationEnabled": False},
    )
    assert put_resp.status_code == 403


def test_settings_persist_and_write_exactly_one_audit_row(client, db_session):
    token = _register_admin(client, db_session)

    initial = client.get("/api/v1/admin/settings", headers={"Authorization": f"Bearer {token}"})
    assert initial.status_code == 200
    assert initial.json()["platformName"] == "OmniModel"

    update = client.put(
        "/api/v1/admin/settings",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "platformName": "Acme Docs",
            "mlflowTrackingUrl": "http://mlflow.internal:5005",
            "gpuAccelerationEnabled": False,
        },
    )
    assert update.status_code == 200
    assert update.json()["platformName"] == "Acme Docs"
    assert update.json()["gpuAccelerationEnabled"] is False

    reread = client.get("/api/v1/admin/settings", headers={"Authorization": f"Bearer {token}"})
    assert reread.json()["platformName"] == "Acme Docs"
    assert reread.json()["mlflowTrackingUrl"] == "http://mlflow.internal:5005"

    from app.models.audit_log import AuditLog

    rows = db_session.query(AuditLog).filter(AuditLog.action == "settings.updated").all()
    assert len(rows) == 1
    assert rows[0].audit_metadata["after"]["platform_name"] == "Acme Docs"
    assert rows[0].audit_metadata["before"]["platform_name"] == "OmniModel"
