"""Integration tests: health probes, security headers, CORS, docs exposure."""

from fastapi.testclient import TestClient

from app.main import create_app

API = "/api/v1"


def test_health_returns_ok_without_sensitive_fields(anon):
    response = anon.get(f"{API}/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert set(body) == {"status", "version", "commit_sha", "time"}
    lowered = response.text.lower()
    for forbidden in ("secret", "password", "database_url", "api_key"):
        assert forbidden not in lowered


def test_deep_health_checks_the_database(anon):
    response = anon.get(f"{API}/health/deep")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["time"].endswith("+00:00")


def test_security_headers_present_on_success_and_error(anon):
    for response in (
        anon.get(f"{API}/health"),
        anon.get(f"{API}/dashboard/summary"),  # 401
    ):
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["X-Frame-Options"] == "DENY"
        assert response.headers["Referrer-Policy"] == "no-referrer"
        assert (
            response.headers["Permissions-Policy"]
            == "camera=(), microphone=(), geolocation=()"
        )
        assert response.headers["Cross-Origin-Opener-Policy"] == "same-origin"
        # Plain-HTTP local development ¶»§q«^