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
        # Plain-HTTP local development must not send HSTS.
        assert "Strict-Transport-Security" not in response.headers


def test_request_id_is_generated_and_echoed(anon):
    generated = anon.get(f"{API}/health")
    assert generated.headers.get("X-Request-ID")
    assert len(generated.headers["X-Request-ID"]) == 32

    supplied = anon.get(f"{API}/health", headers={"X-Request-ID": "client-req-123"})
    assert supplied.headers["X-Request-ID"] == "client-req-123"

    unauthorized = anon.get(f"{API}/auth/me", headers={"X-Request-ID": "client-req-123"})
    assert unauthorized.status_code == 401
    assert unauthorized.headers["X-Request-ID"] == "client-req-123"
    assert unauthorized.json()["error"]["request_id"] == "client-req-123"


def test_unsafe_client_request_id_is_replaced_not_echoed(anon):
    """Client-supplied ids are untrusted: anything outside
    ^[A-Za-z0-9_-]{8,64}$ must be replaced by a generated id (no log
    injection, no reflected control characters)."""
    for hostile in ("bad id with spaces", "toolong-" + "x" * 70, "short", "id;injection=1"):
        response = anon.get(f"{API}/health", headers={"X-Request-ID": hostile})
        echoed = response.headers["X-Request-ID"]
        assert echoed != hostile
        assert len(echoed) == 32  # generated uuid4().hex
        assert " " not in echoed and ";" not in echoed


def test_unknown_route_uses_error_envelope(anon):
    response = anon.get(f"{API}/does-not-exist")
    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "not_found"
    assert error["details"] == []
    assert error["request_id"]


def test_cors_allows_configured_origin_with_credentials(anon):
    preflight = anon.http.options(
        f"{API}/auth/login",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-csrf-token",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert preflight.headers["access-control-allow-credentials"] == "true"
    assert "X-CSRF-Token" in preflight.headers["access-control-allow-headers"]

    evil = anon.get(f"{API}/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in evil.headers


def test_production_mode_hides_docs_and_enables_hsts(settings):
    production = settings.model_copy(
        update={"environment": "production", "session_cookie_secure": True}
    )
    application = create_app(production)
    try:
        with TestClient(application) as http:
            docs = http.get("/docs")
            assert docs.status_code == 404
            assert docs.json()["error"]["code"] == "not_found"

            health = http.get(f"{API}/health")
            assert health.status_code == 200
            assert (
                health.headers["Strict-Transport-Security"]
                == "max-age=31536000; includeSubDomains"
            )
    finally:
        application.state.db.dispose()


def test_health_reports_valid_platform_commit_sha(anon, monkeypatch):
    sha = "abcdef1234567890abcdef1234567890abcdef12"
    monkeypatch.setenv("VERCEL_GIT_COMMIT_SHA", sha)
    response = anon.get(f"{API}/health")
    assert response.status_code == 200
    assert response.json()["commit_sha"] == sha


def test_health_does_not_reflect_invalid_commit_metadata(anon, monkeypatch):
    monkeypatch.setenv("VERCEL_GIT_COMMIT_SHA", "not-a-commit-or-secret")
    monkeypatch.delenv("GIT_COMMIT_SHA", raising=False)
    monkeypatch.delenv("SOURCE_VERSION", raising=False)
    response = anon.get(f"{API}/health")
    assert response.status_code == 200
    assert response.json()["commit_sha"] is None
