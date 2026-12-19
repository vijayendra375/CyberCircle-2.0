"""Integration tests: registration, login, sessions, logout, CSRF and RBAC helper."""

from datetime import timedelta

from app.api.deps import require_role
from app.core.config import get_settings
from app.core.security import hash_token
from app.core.time import utcnow
from app.main import create_app
from app.models.enums import Role
from app.models.user import AuditLog, PrivacySettings, User, UserSession
from app.services.audit import record_audit
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from conftest import API, STUDENT_EMAIL, STUDENT_PASSWORD, ApiClient

NEW_USER = {
    "email": "New.Student@Example.org",
    "password": "StrongPass!2026",
    "display_name": "  New Student  ",
}


def _cookie_token(response) -> str:
    token = response.cookies.get("cybercircle_session")
    assert token, "session cookie was not set"
    return token


# --------------------------------------------------------------------------- #
# Registration
# --------------------------------------------------------------------------- #


def test_register_creates_student_account_and_secure_session(anon, app):
    response = anon.post(f"{API}/auth/register", json=NEW_USER)
    assert response.status_code == 201
    body = response.json()

    assert body["user"]["email"] == "new.student@example.org"
    assert body["user"]["display_name"] == "New Student"
    assert body["user"]["role"] == "student"
    assert body["user"]["preferred_language"] == "en"
    assert "password" not in body["user"]
    assert len(body["csrf_token"]) >= 32
    assert body["session_expires_at"].endswith("Z")

    set_cookie = response.headers["set-cookie"].lower()
    assert "cybercircle_session=" in set_cookie
    assert "httponly" in set_cookie
    assert "samesite=lax" in set_cookie
    assert "secure" not in set_cookie  # local HTTP development

    token = _cookie_token(response)
    with app.state.db.session() as db:
        user = db.scalar(select(User).where(User.email == "new.student@example.org"))
        assert user is not None
        assert user.role == Role.student
        assert user.password_hash.startswith("$2b$12$")
        assert "StrongPass!2026" not in user.password_hash

        privacy = db.get(PrivacySettings, user.id)
        assert privacy is not None

        sessions = db.scalars(
            select(UserSession).where(UserSession.user_id == user.id)
        ).all()
        assert len(sessions) == 1
        # Only the hash of the cookie token is stored server-side.
        assert sessions[0].token_hash == hash_token(token)
        assert token not in sessions[0].token_hash
        assert sessions[0].csrf_token == body["csrf_token"]

        audit = db.scalar(select(AuditLog).where(AuditLog.action == "auth.register"))
        assert audit is not None
        assert audit.user_id == user.id
        assert audit.outcome == "success"
        assert "StrongPass!2026" not in str(audit.detail)

    me = anon.get(f"{API}/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["email"] == "new.student@example.org"
    assert me.json()["csrf_token"] == body["csrf_token"]


def test_register_cannot_self_assign_a_role_or_bypass_password_policy(anon, app):
    payload = {
        **NEW_USER,
        "role": "moderator",
        "is_active": False,
        "password_hash": "chosen-by-attacker",
    }
    response = anon.post(f"{API}/auth/register", json=payload)
    assert response.status_code == 201
    assert response.json()["user"]["role"] == "student"

    with app.state.db.session() as db:
        user = db.scalar(select(User).where(User.email == "new.student@example.org"))
        assert user.role == Role.student
        assert user.is_active is True
        assert user.password_hash.startswith("$2b$12$")


def test_register_rejects_weak_passwords_with_field_details(anon, app):
    weak_passwords = ["Short1", "alllettersonly", "1234567890123", "password123"]
    for index, password in enumerate(weak_passwords):
        response = anon.post(
            f"{API}/auth/register",
            json={**NEW_USER, "email": f"weak{index}@example.org", "password": password},
        )
        assert response.status_code == 422, password
        error = response.json()["error"]
        assert error["code"] == "validation.failed"
        fields = [detail["field"] for detail in error["details"]]
        assert "password" in fields

    with app.state.db.session() as db:
        count = db.scalar(select(func.count(User.id)))
        assert count == 3  # only the three seeded accounts


def test_register_rejects_blank_display_name_and_invalid_email(anon):
    blank = anon.post(
        f"{API}/auth/register", json={**NEW_USER, "display_name": "   "}
    )
    assert blank.status_code == 422
    assert blank.json()["error"]["code"] == "validation.failed"
    assert any(d["field"] == "display_name" for d in blank.json()["error"]["details"])

    bad_email = anon.post(
        f"{API}/auth/register", json={**NEW_USER, "email": "not-an-email"}
    )
    assert bad_email.status_code == 422
    assert any(d["field"] == "email" for d in bad_email.json()["error"]["details"])

    too_long = anon.post(
        f"{API}/auth/register", json={**NEW_USER, "display_name": "x" * 61}
    )
    assert too_long.status_code == 422
    assert any(d["field"] == "display_name" for d in too_long.json()["error"]["details"])


def test_register_rejects_duplicate_email_case_insensitively(anon, app):
    response = anon.post(
        f"{API}/auth/register",
        json={**NEW_USER, "email": STUDENT_EMAIL.upper()},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"
    assert "set-cookie" not in response.headers
    with app.state.db.session() as db:
        assert db.scalar(select(func.count(User.id))) == 3


# --------------------------------------------------------------------------- #
# Login
# --------------------------------------------------------------------------- #


def test_login_succeeds_with_case_insensitive_email_and_audits(anon, app):
    response = anon.post(
        f"{API}/auth/login",
        json={"email": "  STUDENT@demo.cybercircle.example ", "password": STUDENT_PASSWORD},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["user"]["email"] == STUDENT_EMAIL
    assert body["user"]["role"] == "student"
    assert body["csrf_token"]
    _cookie_token(response)

    with app.state.db.session() as db:
        audit = db.scalar(
            select(AuditLog).where(
                AuditLog.action == "auth.login", AuditLog.outcome == "success"
            )
        )
        assert audit is not None
        assert audit.user_id == body["user"]["id"]


def test_login_failures_are_generic_and_audited_without_raw_email(anon, app):
    wrong_password = anon.post(
        f"{API}/auth/login",
        json={"email": STUDENT_EMAIL, "password": "WrongPassword!2026"},
    )
    unknown_email = anon.post(
        f"{API}/auth/login",
        json={"email": "nobody@example.org", "password": "WrongPassword!2026"},
    )
    for response in (wrong_password, unknown_email):
        assert response.status_code == 401
        assert "set-cookie" not in response.headers
        error = response.json()["error"]
        assert error["code"] == "auth.required"

    # Identical wording: no account enumeration.
    assert (
        wrong_password.json()["error"]["message"] == unknown_email.json()["error"]["message"]
    )

    with app.state.db.session() as db:
        denied = db.scalars(
            select(AuditLog).where(
                AuditLog.action == "auth.login", AuditLog.outcome == "denied"
            )
        ).all()
        assert len(denied) == 2
        for row in denied:
            assert row.user_id is None
            serialized = str(row.detail)
            assert STUDENT_EMAIL not in serialized
            assert "nobody@example.org" not in serialized
            assert "WrongPassword!2026" not in serialized
            assert len(row.detail["email_hash"]) == 16


def test_me_requires_authentication_with_error_envelope(anon):
    response = anon.get(f"{API}/auth/me")
    assert response.status_code == 401
    error = response.json()["error"]
    assert error["code"] == "auth.required"
    assert error["details"] == []
    assert error["request_id"] == response.headers["X-Request-ID"]


def test_me_reflects_the_logged_in_user(student):
    response = student.get(f"{API}/auth/me")
    assert response.status_code == 200
    body = response.json()
    assert body["user"]["email"] == STUDENT_EMAIL
    assert body["csrf_token"] == student.csrf
    assert "password_hash" not in body["user"]


# --------------------------------------------------------------------------- #
# Logout, CSRF and session lifecycle
# --------------------------------------------------------------------------- #


def test_logout_requires_csrf_and_revokes_the_session(anon, app):
    login = anon.login(STUDENT_EMAIL, STUDENT_PASSWORD)
    token = anon.http.cookies.get("cybercircle_session")
    assert token

    # Missing CSRF token is rejected and the session survives.
    missing = anon.post(f"{API}/auth/logout", csrf=False)
    assert missing.status_code == 403
    assert missing.json()["error"]["code"] == "csrf.invalid"
    assert anon.get(f"{API}/auth/me").status_code == 200

    # Wrong CSRF token is rejected too.
    wrong = anon.post(f"{API}/auth/logout", headers={"X-CSRF-Token": "wrong-token"})
    assert wrong.status_code == 403

    logout = anon.post(f"{API}/auth/logout")
    assert logout.status_code == 204
    assert logout.content == b""
    assert "cybercircle_session" in logout.headers.get("set-cookie", "")
    assert "max-age=0" in logout.headers.get("set-cookie", "").lower()

    # Replaying the old cookie after logout fails: the server-side row is gone.
    assert token
    replayed = anon.http.get(
        f"{API}/auth/me", headers={"Cookie": f"cybercircle_session={token}"}
    )
    assert replayed.status_code == 401

    with app.state.db.session() as db:
        remaining = db.scalar(select(func.count(UserSession.id)))
        assert remaining == 0
        audit = db.scalar(select(AuditLog).where(AuditLog.action == "auth.logout"))
        assert audit is not None
        assert audit.user_id == login["user"]["id"]


def test_logout_without_a_session_returns_401(anon):
    response = anon.post(f"{API}/auth/logout")
    assert response.status_code == 401


def test_expired_absolute_session_is_rejected_and_deleted(student, app):
    with app.state.db.session() as db:
        row = db.scalar(select(UserSession))
        row.expires_at = utcnow() - timedelta(minutes=1)
        db.commit()

    response = student.get(f"{API}/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "auth.required"
    with app.state.db.session() as db:
        assert db.scalar(select(func.count(UserSession.id))) == 0


def test_idle_session_expires_after_configured_idle_timeout(student, app, settings):
    with app.state.db.session() as db:
        row = db.scalar(select(UserSession))
        row.last_seen_at = utcnow() - timedelta(minutes=settings.session_idle_minutes + 1)
        db.commit()

    assert student.get(f"{API}/auth/me").status_code == 401
    with app.state.db.session() as db:
        assert db.scalar(select(func.count(UserSession.id))) == 0


def test_stale_last_seen_is_refreshed_on_activity(student, app):
    old = utcnow() - timedelta(minutes=10)
    with app.state.db.session() as db:
        row = db.scalar(select(UserSession))
        row.last_seen_at = old
        db.commit()

    assert student.get(f"{API}/auth/me").status_code == 200
    with app.state.db.session() as db:
        row = db.scalar(select(UserSession))
        refreshed = row.last_seen_at
        if refreshed.tzinfo is None:
            refreshed = refreshed.replace(tzinfo=old.tzinfo)
        assert refreshed > old + timedelta(minutes=5)


def test_inactive_account_cannot_use_an_existing_session(student, app):
    with app.state.db.session() as db:
        user = db.scalar(select(User).where(User.email == STUDENT_EMAIL))
        user.is_active = False
        db.commit()

    assert student.get(f"{API}/auth/me").status_code == 401
    with app.state.db.session() as db:
        assert db.scalar(select(func.count(UserSession.id))) == 0


def test_tampered_or_unknown_session_cookie_is_rejected(anon):
    response = anon.http.get(
        f"{API}/auth/me", headers={"Cookie": "cybercircle_session=forged-token"}
    )
    assert response.status_code == 401


def test_session_cookie_gets_secure_flag_when_configured(settings):
    secure_settings = settings.model_copy(update={"session_cookie_secure": True})
    application = create_app(secure_settings)
    try:
        # Secure cookies are only sent back over HTTPS, so simulate an HTTPS origin.
        with TestClient(application, base_url="https://testserver") as http:
            api = ApiClient(http)
            response = http.post(
                f"{API}/auth/login",
                json={"email": STUDENT_EMAIL, "password": STUDENT_PASSWORD},
            )
            assert response.status_code == 200
            set_cookie = response.headers["set-cookie"].lower()
            assert "secure" in set_cookie
            assert "httponly" in set_cookie
            assert response.headers["Strict-Transport-Security"]
            api._remember(response.json())
            assert api.get(f"{API}/auth/me").status_code == 200
    finally:
        application.state.db.dispose()


# --------------------------------------------------------------------------- #
# Role-based access control dependency
# --------------------------------------------------------------------------- #


def test_require_role_enforces_roles_server_side_and_audits_denials(app):
    @app.get(f"{API}/_test/moderator-only")
    def moderator_only(ctx=Depends(require_role(Role.moderator, Role.admin))):
        return {"email": ctx.user.email}

    with TestClient(app) as http:
        anonymous = http.get(f"{API}/_test/moderator-only")
        assert anonymous.status_code == 401

        for email, password in (
            (STUDENT_EMAIL, STUDENT_PASSWORD),
            ("parent@demo.cybercircle.example", "DemoParent!2026"),
        ):
            api = ApiClient(http)
            api.login(email, password)
            denied = api.get(f"{API}/_test/moderator-only")
            assert denied.status_code == 403
            error = denied.json()["error"]
            assert error["code"] == "authz.denied"
            assert set(error["message"].lower().split()) >= {"do", "not", "have"}

        moderator = ApiClient(http)
        moderator.login("moderator@demo.cybercircle.example", "DemoModerator!2026")
        allowed = moderator.get(f"{API}/_test/moderator-only")
        assert allowed.status_code == 200
        assert allowed.json()["email"] == "moderator@demo.cybercircle.example"

    with app.state.db.session() as db:
        denials = db.scalars(
            select(AuditLog).where(AuditLog.action == "authz.denied")
        ).all()
        assert len(denials) == 2
        for row in denials:
            assert row.outcome == "denied"
            assert row.detail["path"] == f"{API}/_test/moderator-only"
            assert row.detail["required_roles"] == ["moderator", "admin"]


def test_audit_helper_supports_commit_flag(app):
    with app.state.db.session() as db:
        record_audit(db, "test.event", user_id=None, detail={"ok": True}, commit=True)
        assert db.scalar(select(func.count(AuditLog.id)).where(AuditLog.action == "test.event")) == 1


def test_get_settings_is_cached_and_reads_configuration():
    get_settings.cache_clear()
    first = get_settings()
    second = get_settings()
    assert first is second
    assert first.api_prefix == "/api/v1"
    get_settings.cache_clear()
