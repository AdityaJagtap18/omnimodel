import io

from tests.conftest import unique_email
from tests.helpers import promote_to_admin


def _register_admin(client, db_session):
    email = unique_email()
    resp = client.post(
        "/api/v1/auth/register", json={"email": email, "password": "correct-password-1", "name": "Admin"}
    )
    promote_to_admin(db_session, email)
    return resp.json()["accessToken"]


def test_dataset_upload_rejects_unsupported_extension(client, db_session):
    token = _register_admin(client, db_session)
    resp = client.post(
        "/api/v1/datasets",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("dataset.exe", io.BytesIO(b"not a dataset"), "application/octet-stream")},
        data={"name": "bad", "type": "Invoice"},
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "unsupported_file_type"


def test_dataset_upload_rejects_oversized_file(client, db_session, monkeypatch):
    from app.config import get_settings

    token = _register_admin(client, db_session)
    settings = get_settings()
    monkeypatch.setattr(settings, "max_dataset_upload_bytes", 10)
    resp = client.post(
        "/api/v1/datasets",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("dataset.jsonl", io.BytesIO(b'{"a": 1}\n' * 5), "application/json")},
        data={"name": "big", "type": "Invoice"},
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "file_too_large"


def test_dataset_upload_success_and_validation_stub(client, db_session):
    token = _register_admin(client, db_session)
    resp = client.post(
        "/api/v1/datasets",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("dataset.jsonl", io.BytesIO(b'{"input": "a", "output": "b"}\n'), "application/json")},
        data={"name": "good", "type": "Invoice"},
    )
    assert resp.status_code == 202
    body = resp.json()
    assert body["validationStatus"] == "processing"

    dataset_id = body["id"]
    get_resp = client.get(f"/api/v1/datasets/{dataset_id}", headers={"Authorization": f"Bearer {token}"})
    assert get_resp.status_code == 200


def test_dataset_duplicate_upload_rejected(client, db_session):
    token = _register_admin(client, db_session)
    file_bytes = b'{"input": "a", "output": "b"}\n'
    first = client.post(
        "/api/v1/datasets",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("dataset1.jsonl", io.BytesIO(file_bytes), "application/json")},
        data={"name": "d1", "type": "Invoice"},
    )
    assert first.status_code == 202
    second = client.post(
        "/api/v1/datasets",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("dataset2.jsonl", io.BytesIO(file_bytes), "application/json")},
        data={"name": "d2", "type": "Invoice"},
    )
    assert second.status_code == 409


def test_dataset_reupload_after_delete_is_allowed(client, db_session):
    token = _register_admin(client, db_session)
    file_bytes = b'{"input": "x", "output": "y"}\n'
    first = client.post(
        "/api/v1/datasets",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("d1.jsonl", io.BytesIO(file_bytes), "application/json")},
        data={"name": "d1", "type": "Invoice"},
    )
    dataset_id = first.json()["id"]
    client.delete(f"/api/v1/datasets/{dataset_id}", headers={"Authorization": f"Bearer {token}"})

    second = client.post(
        "/api/v1/datasets",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("d2.jsonl", io.BytesIO(file_bytes), "application/json")},
        data={"name": "d2", "type": "Invoice"},
    )
    assert second.status_code == 202
    assert second.json()["id"] != dataset_id


def test_dataset_delete_marks_tombstone(client, db_session):
    token = _register_admin(client, db_session)
    upload = client.post(
        "/api/v1/datasets",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("dataset.jsonl", io.BytesIO(b'{"a": 1}\n'), "application/json")},
        data={"name": "to-delete", "type": "Invoice"},
    )
    dataset_id = upload.json()["id"]

    delete_resp = client.delete(f"/api/v1/datasets/{dataset_id}", headers={"Authorization": f"Bearer {token}"})
    assert delete_resp.status_code == 204

    get_resp = client.get(f"/api/v1/datasets/{dataset_id}", headers={"Authorization": f"Bearer {token}"})
    assert get_resp.status_code == 404  # soft-deleted, excluded from reads

    from sqlalchemy import select
    from app.models.file_tombstone import FileTombstone

    tombstones = db_session.execute(
        select(FileTombstone).where(FileTombstone.entity_type == "dataset")
    ).scalars().all()
    assert len(tombstones) == 1
    assert tombstones[0].status == "pending"


def test_document_upload_path_traversal_filename_rejected(client):
    resp = client.post(
        "/api/v1/auth/register", json={"email": unique_email(), "password": "correct-password-1", "name": "User"}
    )
    token = resp.json()["accessToken"]
    upload_resp = client.post(
        "/api/v1/documents",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("../../etc/passwd.txt", io.BytesIO(b"hello"), "text/plain")},
    )
    assert upload_resp.status_code == 422
    assert upload_resp.json()["code"] == "unsafe_filename"
