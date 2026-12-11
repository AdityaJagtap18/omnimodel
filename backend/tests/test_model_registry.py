from tests.conftest import unique_email
from tests.helpers import promote_to_admin


def _register_admin(client, db_session):
    email = unique_email()
    resp = client.post(
        "/api/v1/auth/register", json={"email": email, "password": "correct-password-1", "name": "Admin"}
    )
    promote_to_admin(db_session, email)
    # Token embeds role at issue time, but admin gating re-reads from DB (docs/backend/06-security-design.md §6.7),
    # so a fresh request with the original token is already treated as admin.
    return resp.json()["accessToken"]


def test_base_model_create_is_async_job(client, db_session):
    admin_token = _register_admin(client, db_session)

    create_resp = client.post(
        "/api/v1/models/base",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"sourceRef": "Qwen/Qwen2.5-1.5B-Instruct", "source": "huggingface"},
    )
    assert create_resp.status_code == 202
    job_id = create_resp.json()["jobId"]
    assert create_resp.json()["status"] == "queued"

    # Simulate the worker picking up the job (no RQ worker process runs in this test suite).
    from app.workers.jobs.model_registration_stub import run_model_registration

    run_model_registration(job_id, {"source_ref": "Qwen/Qwen2.5-1.5B-Instruct", "source": "huggingface"})

    job_status = client.get(f"/api/v1/jobs/{job_id}", headers={"Authorization": f"Bearer {admin_token}"})
    assert job_status.json()["status"] == "completed"

    list_resp = client.get("/api/v1/models/base", headers={"Authorization": f"Bearer {admin_token}"})
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1
    assert list_resp.json()[0]["sourceRef"] == "Qwen/Qwen2.5-1.5B-Instruct"


def test_non_admin_cannot_create_base_model(client):
    resp = client.post(
        "/api/v1/auth/register", json={"email": unique_email(), "password": "correct-password-1", "name": "User"}
    )
    token = resp.json()["accessToken"]
    create_resp = client.post(
        "/api/v1/models/base",
        headers={"Authorization": f"Bearer {token}"},
        json={"sourceRef": "some/model", "source": "huggingface"},
    )
    assert create_resp.status_code == 403


def test_any_authenticated_user_can_list_base_models(client, db_session):
    admin_token = _register_admin(client, db_session)
    client.post(
        "/api/v1/models/base",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"sourceRef": "org/model-a", "source": "huggingface"},
    )

    resp = client.post(
        "/api/v1/auth/register", json={"email": unique_email(), "password": "correct-password-1", "name": "User"}
    )
    user_token = resp.json()["accessToken"]
    list_resp = client.get("/api/v1/models/base", headers={"Authorization": f"Bearer {user_token}"})
    assert list_resp.status_code == 200
