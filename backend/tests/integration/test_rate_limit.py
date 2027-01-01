"""Integration tests: rate-limiting middleware behaviour on lockout paths."""

from datetime import timedelta

from fastapi.testclient import TestClient

from app.core.security import hash_token, new_csrf_token, new_session_token
from app.core.time import utcnow
from app.main import create_app
from app.models.user import User, UserSession
from conftest import API, MODERATOR_EMAIL, MODERATOR_PASSWORD, STUDENT_EMAIL, STUDENT_PASSWORD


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
            assert error["request_id"] == blocked.headers["X-¶»§q«^