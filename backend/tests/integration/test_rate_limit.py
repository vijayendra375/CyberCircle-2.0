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
            assert error["request_id"] == blocked.headers["X-Request-ID"]
            retry_after = int(blocked.headers["Retry-After"])
            assert 1 <= retry_after <= 61
            assert blocked.headers["X-Content-Type-Options"] == "nosniff"
            assert "set-cookie" not in blocked.headers

            # Safe methods and other route classes are not affected by the auth bucket.
            for _ in range(5):
                assert http.get(f"{API}/health").status_code == 200
            assert http.get(f"{API}/auth/me").status_code == 401
            assert http.post(f"{API}/privacy/delete", json={"confirm": True}).status_code == 401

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


def test_two_hundred_auth_requests_from_one_shared_ip_are_not_blocked(settings):
    """A 200-student signup/login burst on one school NAT stays under the cap."""
    application = _limited_app(settings)
    try:
        with TestClient(application) as http:
            for _ in range(200):
                response = http.post(f"{API}/auth/register", json={})
                # Invalid payloads still exercise the auth limiter, without
                # creating accounts or sending email.
                assert response.status_code == 422, response.text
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
            assert first.status_code == 202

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
    for index in range(9):
        # Use a distinct email per attempt so the progressive lockout tracker
        # (a separate security control) does not lock out STUDENT_EMAIL and
        # mask the rate-limiting behaviour under test. 9 attempts stay under
        # the client-global failure threshold (10) so the test client itself
        # is not blocked.
        response = client.post(
            f"{API}/auth/login",
            json={"email": f"wrong{index}@example.org", "password": wrong["password"]},
        )
        assert response.status_code == 401
    # With rate limiting disabled, a correct login on STUDENT_EMAIL still works.
    response = client.post(
        f"{API}/auth/login",
        json={"email": STUDENT_EMAIL, "password": STUDENT_PASSWORD},
    )
    assert response.status_code == 200


def test_rate_limit_and_lockout_are_complementary(settings):
    """Rate limiting (middleware) blocks requests before they reach the
    login endpoint, while lockout (endpoint) tracks failures that get through.
    With a tight rate limit, 429 is returned before lockout can trigger."""
    application = _limited_app(settings, rate_limit_enabled=True, rate_limit_auth_per_minute=2)
    try:
        with TestClient(application) as http:
            wrong = {"email": STUDENT_EMAIL, "password": "WrongPassword!2026"}

            # 2 wrong attempts are allowed by rate limiting (limit=2) and
            # recorded by the lockout tracker.
            for _ in range(2):
                response = http.post(f"{API}/auth/login", json=wrong)
                assert response.status_code == 401

            # 3rd attempt is rate-limited by middleware (429) before the
            # lockout tracker even sees it.
            blocked = http.post(f"{API}/auth/login", json=wrong)
            assert blocked.status_code == 429
            assert blocked.json()["error"]["code"] == "rate_limited"

            # A correct login is also rate-limited (same middleware bucket).
            correct = http.post(
                f"{API}/auth/login",
                json={"email": STUDENT_EMAIL, "password": STUDENT_PASSWORD},
            )
            assert correct.status_code == 429
    finally:
        application.state.db.dispose()


def test_privacy_endpoint_is_rate_limited(settings):
    """Password re-authentication endpoints are rate-limited (CC-001).

    Repeated incorrect passwords on /privacy/delete are throttled so an
    attacker cannot perform unlimited bcrypt attempts against a user's
    password.
    """
    application = _limited_app(settings, rate_limit_enabled=True, rate_limit_privacy_per_minute=2)
    try:
        with TestClient(application) as http:
            # Log in as the student first (requires auth cookie).
            login_resp = http.post(
                f"{API}/auth/login",
                json={"email": STUDENT_EMAIL, "password": STUDENT_PASSWORD},
            )
            assert login_resp.status_code == 200
            csrf_token = login_resp.json()["csrf_token"]
            cookies = login_resp.cookies

            # 2 wrong-password delete attempts are allowed.
            for _ in range(2):
                response = http.post(
                    f"{API}/privacy/delete",
                    json={"confirm": True, "password": "WrongPassword!2026"},
                    headers={"X-CSRF-Token": csrf_token},
                    cookies=cookies,
                )
                assert response.status_code == 422, response.text

            # 3rd attempt is rate-limited by middleware (429).
            blocked = http.post(
                f"{API}/privacy/delete",
                json={"confirm": True, "password": "WrongPassword!2026"},
                headers={"X-CSRF-Token": csrf_token},
                cookies=cookies,
            )
            assert blocked.status_code == 429
            assert blocked.json()["error"]["code"] == "rate_limited"
            assert "Retry-After" in blocked.headers

            # A correct-password delete is also rate-limited (same bucket).
            correct = http.post(
                f"{API}/privacy/delete",
                json={"confirm": True, "password": STUDENT_PASSWORD},
                headers={"X-CSRF-Token": csrf_token},
                cookies=cookies,
            )
            assert correct.status_code == 429
    finally:
        application.state.db.dispose()


def test_safety_assistant_endpoint_is_rate_limited(settings):
    """Safety assistant endpoint is rate-limited (CC-001).

    Repeated requests from the same client are throttled so an attacker
    cannot spam the safety assistant endpoint.
    """
    application = _limited_app(settings, rate_limit_enabled=True, rate_limit_privacy_per_minute=2)
    try:
        with TestClient(application) as http:
            # Log in as the student first (requires auth cookie).
            login_resp = http.post(
                f"{API}/auth/login",
                json={"email": STUDENT_EMAIL, "password": STUDENT_PASSWORD},
            )
            assert login_resp.status_code == 200
            csrf_token = login_resp.json()["csrf_token"]
            cookies = login_resp.cookies

            # 2 safety assistant requests are allowed.
            for _ in range(2):
                response = http.post(
                    f"{API}/safety-assistant/ask",
                    json={"question": "Is this link safe?", "topic": "suspicious_links"},
                    headers={"X-CSRF-Token": csrf_token},
                    cookies=cookies,
                )
                assert response.status_code == 200, response.text

            # 3rd request is rate-limited by middleware (429).
            blocked = http.post(
                f"{API}/safety-assistant/ask",
                json={"question": "Is this link safe?", "topic": "suspicious_links"},
                headers={"X-CSRF-Token": csrf_token},
                cookies=cookies,
            )
            assert blocked.status_code == 429
            assert blocked.json()["error"]["code"] == "rate_limited"
            assert "Retry-After" in blocked.headers

            # A correct request is also rate-limited (same bucket).
            correct = http.post(
                f"{API}/safety-assistant/ask",
                json={"question": "Is this suspicious?", "topic": "suspicious_links"},
                headers={"X-CSRF-Token": csrf_token},
                cookies=cookies,
            )
            assert correct.status_code == 429
    finally:
        application.state.db.dispose()


def test_safety_assistant_endpoint_requires_authentication(settings):
    """Safety assistant endpoint requires authentication."""
    application = _limited_app(settings, rate_limit_enabled=False)
    try:
        with TestClient(application) as http:
            response = http.post(
                f"{API}/safety-assistant/ask",
                json={"question": "Is this link safe?", "topic": "suspicious_links"},
            )
            assert response.status_code == 401
            assert response.json()["error"]["code"] == "auth.required"
    finally:
        application.state.db.dispose()


def test_safety_assistant_endpoint_requires_csrf(settings):
    """Safety assistant endpoint requires CSRF token on unsafe methods."""
    application = _limited_app(settings, rate_limit_enabled=False)
    try:
        with TestClient(application) as http:
            # Log in first.
            login_resp = http.post(
                f"{API}/auth/login",
                json={"email": STUDENT_EMAIL, "password": STUDENT_PASSWORD},
            )
            assert login_resp.status_code == 200
            csrf_token = login_resp.json()["csrf_token"]
            cookies = login_resp.cookies

            # Missing CSRF token is rejected.
            missing = http.post(
                f"{API}/safety-assistant/ask",
                json={"question": "Is this link safe?", "topic": "suspicious_links"},
                cookies=cookies,
            )
            assert missing.status_code == 403
            assert missing.json()["error"]["code"] == "csrf.invalid"

            # Valid CSRF token allows the request.
            allowed = http.post(
                f"{API}/safety-assistant/ask",
                json={"question": "Is this link safe?", "topic": "suspicious_links"},
                headers={"X-CSRF-Token": csrf_token},
                cookies=cookies,
            )
            assert allowed.status_code == 200
    finally:
        application.state.db.dispose()


def test_authenticated_scan_limits_are_per_user_behind_shared_nat(settings):
    """One student's scans must not consume another student's shared-IP quota."""
    application = _limited_app(settings, rate_limit_scan_per_minute=1)
    try:
        with TestClient(application) as first, TestClient(application) as second:
            first_login = first.post(
                f"{API}/auth/login",
                json={"email": STUDENT_EMAIL, "password": STUDENT_PASSWORD},
            )
            second_login = second.post(
                f"{API}/auth/login",
                json={"email": MODERATOR_EMAIL, "password": MODERATOR_PASSWORD},
            )
            assert first_login.status_code == 200
            assert second_login.status_code == 200

            first_headers = {"X-CSRF-Token": first_login.json()["csrf_token"]}
            second_headers = {"X-CSRF-Token": second_login.json()["csrf_token"]}

            # The first request reaches routing (405 because this test path is
            # intentionally not a scan endpoint); its user's bucket is consumed.
            assert first.post(f"{API}/scans/1", headers=first_headers).status_code == 405
            assert first.post(f"{API}/scans/1", headers=first_headers).status_code == 429

            # A different authenticated user behind the same test-client IP
            # receives an independent scan allowance.
            assert second.post(f"{API}/scans/1", headers=second_headers).status_code == 405
    finally:
        application.state.db.dispose()


def test_two_hundred_public_demo_scans_share_one_ip(settings):
    """Public demo keeps an IP abuse ceiling without blocking a 200-user NAT burst."""
    application = _limited_app(settings, rate_limit_scan_per_minute=30)
    try:
        with TestClient(application) as http:
            for _ in range(200):
                response = http.post(
                    f"{API}/scans/demo/message",
                    json={"text": "A school safety reminder about suspicious messages."},
                )
                assert response.status_code == 200, response.text
    finally:
        application.state.db.dispose()


def test_two_hundred_authenticated_users_share_one_ip_without_scan_throttle(settings):
    """Disposable-database burst simulation for a 200-user shared Wi-Fi NAT."""
    application = _limited_app(settings, rate_limit_scan_per_minute=30)
    tokens: list[tuple[str, str]] = []
    try:
        with application.state.db.session() as db:
            now = utcnow()
            for index in range(200):
                user = User(
                    email=f"shared-wifi-{index}@example.test",
                    display_name=f"Shared Wi-Fi {index}",
                    password_hash="synthetic-test-hash-not-used-for-auth",
                    is_verified=True,
                )
                db.add(user)
                db.flush()
                token = new_session_token()
                csrf = new_csrf_token()
                db.add(
                    UserSession(
                        user_id=user.id,
                        token_hash=hash_token(token),
                        csrf_token=csrf,
                        expires_at=now + timedelta(days=1),
                    )
                )
                tokens.append((token, csrf))

        with TestClient(application) as http:
            for token, csrf in tokens:
                response = http.post(
                    f"{API}/scans/1",
                    cookies={settings.session_cookie_name: token},
                    headers={"X-CSRF-Token": csrf},
                )
                # 405 means the request passed both security middleware layers
                # and reached routing; 429 would mean the shared NAT was blocked.
                assert response.status_code == 405, response.text
    finally:
        application.state.db.dispose()



def test_authenticated_feature_limits_are_per_user_behind_shared_nat(settings):
    """A user's community/privacy quota must not consume another user's quota."""
    application = _limited_app(settings, rate_limit_privacy_per_minute=1)
    sessions: list[tuple[str, str]] = []
    try:
        with application.state.db.session() as db:
            now = utcnow()
            for index in range(2):
                user = User(
                    email=f"shared-privacy-{index}@example.test",
                    display_name=f"Shared Privacy {index}",
                    password_hash="synthetic-test-hash-not-used-for-auth",
                    is_verified=True,
                )
                db.add(user)
                db.flush()
                token = new_session_token()
                csrf = new_csrf_token()
                db.add(
                    UserSession(
                        user_id=user.id,
                        token_hash=hash_token(token),
                        csrf_token=csrf,
                        expires_at=now + timedelta(days=1),
                    )
                )
                sessions.append((token, csrf))

        with TestClient(application) as http:
            first_token, first_csrf = sessions[0]
            second_token, second_csrf = sessions[1]
            first = http.post(
                f"{API}/safety-assistant/ask",
                json={"question": "Is this link safe?", "topic": "suspicious_links"},
                cookies={settings.session_cookie_name: first_token},
                headers={"X-CSRF-Token": first_csrf},
            )
            assert first.status_code == 200, first.text

            # The first account is throttled after its own allowance is used.
            first_again = http.post(
                f"{API}/safety-assistant/ask",
                json={"question": "Is this suspicious?", "topic": "suspicious_links"},
                cookies={settings.session_cookie_name: first_token},
                headers={"X-CSRF-Token": first_csrf},
            )
            assert first_again.status_code == 429

            # A second account on the same client IP has an independent bucket.
            second = http.post(
                f"{API}/safety-assistant/ask",
                json={"question": "Is this link safe?", "topic": "suspicious_links"},
                cookies={settings.session_cookie_name: second_token},
                headers={"X-CSRF-Token": second_csrf},
            )
            assert second.status_code == 200, second.text
    finally:
        application.state.db.dispose()
