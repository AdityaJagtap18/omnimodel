import fakeredis
import pytest

from tests.conftest import unique_email


@pytest.fixture(autouse=True)
def _fake_redis(monkeypatch):
    """RQ needs a Redis connection; use an in-memory fake so tests don't require a live Redis server
    for job-queue bookkeeping (the job body itself still runs against the real Postgres)."""
    fake = fakeredis.FakeStrictRedis()
    monkeypatch.setattr("app.workers.queue._redis_conn", None)
    monkeypatch.setattr("app.workers.queue.Redis.from_url", lambda *_a, **_k: fake)
    yield


def _register(client):
    email = unique_email()
    resp = client.post(
        "/api/v1/auth/register", json={"email": email, "password": "correct-password-1", "name": "User"}
    )
    return resp.json()["accessToken"]


def test_outbox_to_rq_to_completion_pipeline(client, db_session):
    import uuid

    from app.services.outbox_service import enqueue_job
    from app.workers.dispatcher import dispatch_pending
    from app.workers.jobs.ping import run_ping

    job = enqueue_job(db_session, kind="ping", queue="default", payload={"hello": "world"})
    db_session.commit()
    assert job.status == "queued"

    from sqlalchemy import select

    from app.models.outbox import Outbox

    outbox_row = db_session.execute(select(Outbox).where(Outbox.job_id == job.id)).scalar_one()
    assert outbox_row.dispatched is False

    dispatched_count = dispatch_pending()
    assert dispatched_count == 1

    db_session.refresh(outbox_row)
    assert outbox_row.dispatched is True

    # Simulate the RQ worker actually executing the job body (no live worker process in this suite).
    run_ping(str(job.id), {"hello": "world"})

    db_session.refresh(job)
    assert job.status == "completed"
    assert job.result == {"message": "pong", "echo": {"hello": "world"}}


def test_job_status_endpoint(client):
    token = _register(client)

    import uuid as uuid_module

    from app.db.session import SessionLocal
    from app.services.outbox_service import enqueue_job

    db = SessionLocal()
    job = enqueue_job(db, kind="ping", queue="default", payload={})
    db.commit()
    job_id = str(job.id)
    db.close()

    resp = client.get(f"/api/v1/jobs/{job_id}", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    assert resp.json()["status"] == "queued"


def test_job_not_found_returns_404(client):
    token = _register(client)
    resp = client.get(
        "/api/v1/jobs/00000000-0000-0000-0000-000000000000", headers={"Authorization": f"Bearer {token}"}
    )
    assert resp.status_code == 404
