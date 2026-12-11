import io

from tests.conftest import unique_email


def _register_and_login(client, password="correct-password-1"):
    email = unique_email()
    resp = client.post("/api/v1/auth/register", json={"email": email, "password": password, "name": "User"})
    token = resp.json()["accessToken"]
    return token, email


def test_user_cannot_access_another_users_document(client):
    token_a, _ = _register_and_login(client)
    token_b, _ = _register_and_login(client)

    upload_resp = client.post(
        "/api/v1/documents",
        headers={"Authorization": f"Bearer {token_a}"},
        files={"file": ("notes.txt", io.BytesIO(b"hello world"), "text/plain")},
    )
    assert upload_resp.status_code == 202
    document_id = upload_resp.json()["id"]

    # Owner can delete it.
    other_delete = client.delete(
        f"/api/v1/documents/{document_id}", headers={"Authorization": f"Bearer {token_b}"}
    )
    # 404, not 403, per docs/backend/06-security-design.md §6.9 (don't confirm the id exists).
    assert other_delete.status_code == 404

    own_delete = client.delete(f"/api/v1/documents/{document_id}", headers={"Authorization": f"Bearer {token_a}"})
    assert own_delete.status_code == 204


def test_user_document_list_is_scoped_to_owner(client):
    token_a, _ = _register_and_login(client)
    token_b, _ = _register_and_login(client)

    client.post(
        "/api/v1/documents",
        headers={"Authorization": f"Bearer {token_a}"},
        files={"file": ("a.txt", io.BytesIO(b"from user a"), "text/plain")},
    )

    list_b = client.get("/api/v1/documents", headers={"Authorization": f"Bearer {token_b}"})
    assert list_b.status_code == 200
    assert list_b.json() == []

    list_a = client.get("/api/v1/documents", headers={"Authorization": f"Bearer {token_a}"})
    assert list_a.status_code == 200
    assert len(list_a.json()) == 1
