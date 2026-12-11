from tests.conftest import unique_email


def _register(client, email=None, password="correct-password-1", name="Test User"):
    email = email or unique_email()
    resp = client.post("/api/v1/auth/register", json={"email": email, "password": password, "name": name})
    return resp, email


def test_register_success(client):
    resp, email = _register(client)
    assert resp.status_code == 201
    body = resp.json()
    assert body["user"]["email"] == email
    assert body["user"]["role"] == "user"
    assert "accessToken" in body


def test_register_duplicate_email(client):
    resp1, email = _register(client)
    assert resp1.status_code == 201
    resp2, _ = _register(client, email=email)
    assert resp2.status_code == 409


def test_login_invalid_credentials(client):
    _, email = _register(client, password="correct-password-1")
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": "wrong-password"})
    assert resp.status_code == 401


def test_login_success_sets_cookies(client):
    _, email = _register(client, password="correct-password-1")
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": "correct-password-1"})
    assert resp.status_code == 200
    assert "refresh_token" in resp.cookies
    assert "csrf_token" in resp.cookies


def test_me_requires_token(client):
    resp = client.get("/api/v1/auth/me")
    assert resp.status_code == 401


def test_me_with_valid_token(client):
    resp, _ = _register(client)
    token = resp.json()["accessToken"]
    me_resp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == resp.json()["user"]["email"]


def test_expired_access_token_rejected(client):
    import jwt as pyjwt
    from datetime import datetime, timedelta, timezone

    from app.config import get_settings

    settings = get_settings()
    resp, _ = _register(client)
    user_id = resp.json()["user"]["id"]
    expired_payload = {
        "sub": user_id,
        "role": "user",
        "iat": datetime.now(timezone.utc) - timedelta(minutes=30),
        "exp": datetime.now(timezone.utc) - timedelta(minutes=15),
    }
    expired_token = pyjwt.encode(expired_payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    me_resp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired_token}"})
    assert me_resp.status_code == 401


def test_refresh_rotation_issues_new_token(client):
    _, email = _register(client, password="correct-password-1")
    login_resp = client.post("/api/v1/auth/login", json={"email": email, "password": "correct-password-1"})
    csrf = login_resp.cookies["csrf_token"]
    refresh_resp = client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": csrf})
    assert refresh_resp.status_code == 200
    assert "accessToken" in refresh_resp.json()


def test_refresh_without_csrf_header_rejected(client):
    _, email = _register(client, password="correct-password-1")
    client.post("/api/v1/auth/login", json={"email": email, "password": "correct-password-1"})
    refresh_resp = client.post("/api/v1/auth/refresh")
    assert refresh_resp.status_code == 403


def test_refresh_token_legitimate_concurrency_returns_cached_response(client):
    """Two near-simultaneous refreshes presenting the SAME not-yet-rotated token both succeed
    with the identical token pair — docs/backend/06-security-design.md §6.4.3."""
    _, email = _register(client, password="correct-password-1")
    login_resp = client.post("/api/v1/auth/login", json={"email": email, "password": "correct-password-1"})
    csrf = login_resp.cookies["csrf_token"]

    first = client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": csrf})
    assert first.status_code == 200

    # Re-present the SAME original token (simulating a second tab's concurrent request)
    # while the rotation-response cache is still live. The CSRF cookie is rotated on every
    # refresh too, so use the client's current one, not the one from the original login.
    client.cookies.set("refresh_token", login_resp.cookies["refresh_token"])
    current_csrf = client.cookies["csrf_token"]
    second = client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": current_csrf})
    assert second.status_code == 200
    assert second.json()["accessToken"] == first.json()["accessToken"]


def test_refresh_token_reuse_detected_and_family_revoked(client, monkeypatch):
    # Force the rotation-response cache window to zero so an immediate replay is
    # unambiguously outside it — i.e. real reuse, not legitimate concurrency (§6.4.3 vs §6.4.5 case 3).
    from app import config as config_module

    monkeypatch.setattr(config_module.get_settings(), "rotation_cache_seconds", 0)

    _, email = _register(client, password="correct-password-1")
    login_resp = client.post("/api/v1/auth/login", json={"email": email, "password": "correct-password-1"})
    csrf = login_resp.cookies["csrf_token"]
    old_refresh_cookie = login_resp.cookies["refresh_token"]

    # First refresh rotates the token — succeeds.
    first = client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": csrf})
    assert first.status_code == 200
    new_refresh_cookie = first.cookies["refresh_token"]
    # The CSRF cookie is also rotated on every refresh; use the current one from here on.
    current_csrf = client.cookies["csrf_token"]

    # Re-presenting the now-rotated old token (simulating a replay, well outside the
    # legitimate-concurrency cache window) must be treated as unambiguous reuse.
    client.cookies.set("refresh_token", old_refresh_cookie)
    second = client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": current_csrf})
    assert second.status_code == 401

    # And because the whole family was revoked, even the token issued by the first
    # (legitimate) rotation no longer works.
    client.cookies.set("refresh_token", new_refresh_cookie)
    third = client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": current_csrf})
    assert third.status_code == 401


def test_logout_revokes_session(client):
    _, email = _register(client, password="correct-password-1")
    login_resp = client.post("/api/v1/auth/login", json={"email": email, "password": "correct-password-1"})
    csrf = login_resp.cookies["csrf_token"]

    logout_resp = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
    assert logout_resp.status_code == 204

    refresh_resp = client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": csrf})
    assert refresh_resp.status_code == 401


def test_admin_only_endpoint_rejects_regular_user(client):
    resp, _ = _register(client)
    token = resp.json()["accessToken"]
    dataset_list = client.get("/api/v1/datasets", headers={"Authorization": f"Bearer {token}"})
    assert dataset_list.status_code == 403
