"""Phase 2.10 hardening regression tests."""

import app.main as main_module
from app.workers.queue import get_redis


def _clear_rate_limit_keys():
    redis = get_redis()
    keys = redis.keys("ratelimit:*")
    if keys:
        redis.delete(*keys)


def test_rate_limited_response_still_carries_cors_headers(client):
    """Regression test for a real bug found during the Phase 2.10 live regression pass: the
    rate-limit middleware returns its 429 before Starlette's CORSMiddleware runs (it is the outer
    layer), so without an explicit origin-echo on that early-return path, a browser reports a
    generic CORS failure instead of the real 429 -- masking the actual problem entirely."""
    original = main_module.settings.enable_rate_limiting
    main_module.settings.enable_rate_limiting = True
    _clear_rate_limit_keys()
    try:
        last_response = None
        for _ in range(main_module.AUTH_RATE_LIMIT[0] + 2):
            last_response = client.post(
                "/api/v1/auth/login",
                json={"email": "nope@example.com", "password": "wrong"},
                headers={"Origin": "http://localhost:4200"},
            )
        assert last_response.status_code == 429
        assert last_response.headers["access-control-allow-origin"] == "http://localhost:4200"
        assert last_response.headers["access-control-allow-credentials"] == "true"
    finally:
        main_module.settings.enable_rate_limiting = original
        _clear_rate_limit_keys()


def test_auth_refresh_does_not_share_the_strict_login_budget(client):
    """Regression test for a real bug found live during the Phase 2.10 regression pass: a few
    full-page reloads (each firing one silent /auth/refresh call) tripped the same strict
    login/register rate limit and spuriously logged a real, already-authenticated user out."""
    original = main_module.settings.enable_rate_limiting
    main_module.settings.enable_rate_limiting = True
    _clear_rate_limit_keys()
    try:
        resp, email = None, "refresh-budget@example.com"
        client.post("/api/v1/auth/register", json={"email": email, "password": "correct-password-1", "name": "T"})
        # Exhaust the strict auth budget with failed logins (not refresh calls).
        for _ in range(main_module.AUTH_RATE_LIMIT[0]):
            client.post("/api/v1/auth/login", json={"email": email, "password": "wrong"})
        refresh_resp = client.post("/api/v1/auth/refresh")
        assert refresh_resp.status_code != 429
    finally:
        main_module.settings.enable_rate_limiting = original
        _clear_rate_limit_keys()


def test_production_cors_wildcard_is_rejected_at_startup(monkeypatch):
    from app.config import Settings

    bad_settings = Settings(environment="production", cors_origins="*")
    monkeypatch.setattr(main_module, "settings", bad_settings)
    try:
        import pytest

        with pytest.raises(RuntimeError, match="CORS_ORIGINS"):
            main_module.create_app()
    finally:
        monkeypatch.undo()
