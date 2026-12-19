"""Integration tests: rate-limiting middleware behaviour on lockout paths."""

from app.main import create_app
from fastapi.testclient import TestClient

from conftest import API, STUDENT_EMAIL, STUDENT_PASSWORD


def _limited_app(settings, **overrides):
    limited = settings.model_copy(update={"rate_limit_enabled": True, **overrides})
    return create_app(limited)


def test_auth_rate_limit_returns_429_with_retry_after(settings):
    application = _limited_app(settings, rate_limit_auth_per_minute=2)
    try:
        with TestClient(application) as http:
            wrong = {"email": STUDENT_EMAIL, "password": "WrongPassword!2026"}
            for _ in range(2):
                response = http.post(f"{API}/auth/login", json=wrong)
                assert response.status_code == 401

            # The third attempt is blocked even if the password is correct.
            blocked = http.post(
                f"{API}/auth/login",
                json={"email": STUDENT_EMAIL, "password": STUDENT_PASSWORD},
            )
            assert blocked.status_code == 429
            error = blocked.json()["error"]
            assert error["code"] == "rate_limited"
            assert error["details"] == []
            assert error["request_id"] == blocked.headers["X-Request-ID"]
            retry_after = int(blocked.headers["Retry-After"])
            assert 1 <= retry_after <= 61
            assert blocked.headers["X-Content-Type-Options"] == "nosniff"
            assert "set-cookie" not in blocked.headers

            # Safe methods and other route classes are not affected by the auth bucket.
            for _ in range(5):
                assert http.get(f"{API}/health").status_code == 200
            assert http.get(f"{API}/auth/me").status_code == 401
            assert (
                http.post(f"{API}/privacy/delete", json={"confirm": True}).status_code == 401
            )

            # CORS preflight (OPTIONS) is never rate limited.
            preflight = http.options(
                f"{API}/auth/login",
                headers={
                    "Origin": "http://localhost:3000",
                    "Access-Control-Request-Method": "POST",
                },
            )
            assert preflight.status_code == 200
    finally:
        application.state.db.dispose()


def test_registration_shares_the_auth_rate_limit_bucket(settings):
    application = _limited_app(settings, rate_limit_auth_per_minute=1)
    try:
        with TestClient(application) as http:
            first = http.post(
                f"{API}/auth/register",
                json={
                    "email": "limited@example.org",
                    "password": "StrongPass!2026",
                    "display_name": "Rate Limited",
                },
            )
            assert first.status_code == 201

            second = http.post(
                f"{API}/auth/login",
                json={"email": STUDENT_EMAIL, "password": STUDENT_PASSWORD},
            )
            assert second.status_code == 429
            assert second.json()["error"]["code"] == "rate_limited"
    finally:
        application.state.db.dispose()


def test_scan_route_class_is_rate_limited_separately(settings):
    application = _limited_app(settings, rate_limit_scan_per_minute=1)
    try:
        with TestClient(application) as http:
            # No POST handler exists for /scans/{id} yet (Phase 2); the limiter still
            # applies to the scan route class before routing rejects the method.
            first = http.post(f"{API}/scans/1")
            assert first.status_code == 405
            second = http.post(f"{API}/scans/1")
            assert second.status_code == 429
            assert second.json()["error"]["code"] == "rate_limited"

            # Auth attempts use a different bucket and remain possible.
            login = http.post(
                f"{API}/auth/login",
                json={"email": STUDENT_EMAIL, "password": STUDENT_PASSWORD},
            )
            assert login.status_code == 200
    finally:
        application.state.db.dispose()


def test_rate_limit_disabled_never_blocks(settings, client):
    assert settings.rate_limit_enabled is False
    wrong = {"email": STUDENT_EMAIL, "password": "WrongPassword!2026"}
    for _ in range(15):
        response = client.post(f"{API}/auth/login", json=wrong)
        assert response.status_code == 401
    assert (
        client.post(
            f"{API}/auth/login",
            json={"email": STUDENT_EMAIL, "password": STUDENT_PASSWORD},
        ).status_code
        == 200
    )
