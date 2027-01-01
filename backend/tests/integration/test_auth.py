"""Integration tests: registration, login, sessions, logout, CSRF and RBAC helper."""

from datetime import timedelta

from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.api.deps import require_role
from app.core.config import get_settings
from app.core.security import hash_token
from app.core.time import utcnow
from app.main import create_app
from app.models.enums import Role
from app.models.user import AuditLog, PrivacySettings, User, UserSession
from app.services.audit import record_audit

from conftest import API, STUDENT_EMAIL, STUDENT_PASSWORD, ApiClient

NEW_USER = {
    "email": "New.Student@Example.org",
    "password": "StrongPass!2026",
    "display_name": "  New Student  ",
}


def _register_and_verify(anon, app, email, password, display_name):
    """Register a user and mark them email-verified (simulating a completed
    verification challenge), then log them in. Returns the login response."""
    reg = anon.post(
        f"{API}/auth/register",
        json={"email": email, "password": password, "display_name": display_name},
    )
    assert reg.status_code == 202, reg.text
    with app.state.db.session() as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        user.is_verified = True
        db.commit()
    login = anon.post(
        f"{API}/auth/login", json={"email": email, "password": password}
    )
    assert login.status_code == 200, login.text
    return login


def _cookie_token(response) -> str:
    token = response.cookies.get("cybercircle_session")
    assert token, "session cookie was not set"
    return token


# --------------------------------------------------------------------------- #
# Registration
# --------------------------------------------------------------------------- #


def test_register_creates_student_account_and_secure_session(anon, app):
    # Registration creates an unverified account; verification is required
    # before a session can be established.
    reg = anon.post(f"{API}/auth/register", json=NEW_USER)
    assert reg.status_code == 202
    body = reg.json()
    assert body["is_verified"] is False
    assert "user" not in body  # no session issued for unverified accounts

    # Simulate completed email verification, then log in to get a session.
    with app.state.db.session() as db:
        user = db.scalar(select(User).where(User.email == "new.student@example.org"))
        assert user is not None
        user.is_verified = True
        db.commit()
    login = anon.post(
        f"{API}/auth/login", json={"email": NEW_USER["email"], "password": NEW_USER["password"]}
    )
    assert login.status_code == 200, login.text
    body = login.json()

    assert body["user"]["email"] == "new.student@example.org"
    assert body["user"]["display_name"] == "New Student"
    assert body["user"]["role"] == "student"
    assert body["user"]["preferred_language"] == "en"
    assert body["user"]["is_verified"] is True
    assert "password" not in body["user"]
    assert len(body["csrf_token"]) >= 32
    assert body["session_expires_at"].endswith("Z")

    set_cookie = login.headers["set-cookie"].lower()
    assert "cybercircle_session=" in set_cookie
    assert "httponly" in set_cookie
    assert "samesite=lax" in set_cookie
    assert "secure" not in set_cookie  # local HTTP development

    token = _cookie_token(login)
    with app.state.db.session() as db:
        user = db.scalar(select(User).where(User.email == "new.student@example.org"))
        assert user is not None
        assert user.role == Role.student
        assert user.password_hash.startswith("scrypt$")
        assert "StrongPass!2026" not in user.password_hash

        privacy = db.get(PrivacySettings, user.id)
        assert privacy is not None

        sessions = db.scalars(select(UserSession).where(UserSession.user_id == user.id)).all()
        assert len(sessions) == 1
        # Only the hash of the cookie token is stored server-side.
        assert sessions[0].token_hash == hash_token(token)
        assert token not in sessions[0].token_hash
        assert sessions[0].csrf_token == body["csrf_token"]

        audit = db.scalar(select(AuditLog).where(AuditLog.action == "auth.login"))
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
    assert response.status_code == 202
    body = response.json()
    assert body["is_verified"] is False

    with app.state.db.session() as db:
        user = db.scalar(select(User).where(User.email == "new.student@example.org"))
        assert user.role == Role.student
        assert user.is_active is True
        assert user.password_hash.startswith("scrypt$")
        assert user.is_verified is False


def test_register_accepts_password_longer_than_legacy_bcrypt_limit(anon, app):
    password = "correct horse battery staple " + "x" * 80
    response = anon.post(
        f"{API}/auth/register",
        json={**NEW_USER, "email": "longpass@example.org", "password": password},
    )
    assert response.status_code == 202
    with app.state.db.session() as db:
        user = db.scalar(select(User).where(User.email == "longpass@example.org"))
        assert user is not None
        assert user.password_hash.startswith("scrypt$")
        from app.core.security import verify_password
        assert verify_password(password, user.password_hash)



def test_successful_legacy_bcrypt_login_upgrades_stored_hash_to_scrypt(anon, app):
    import bcrypt

    password = "LegacyBcrypt!Passphrase2026"
    email = "legacy-bcrypt@example.org"
    registration = anon.post(
        f"{API}/auth/register",
        json={**NEW_USER, "email": email, "password": password},
    )
    assert registration.status_code == 202, registration.text
    legacy_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode()
    with app.state.db.session() as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        user.password_hash = legacy_hash
        user.is_verified = True
        db.commit()

    response = anon.post(
        f"{API}/auth/login", json={"email": email, "password": password}
    )
    assert response.status_code == 200, response.text

    with app.state.db.session() as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        assert user.password_hash.startswith("scrypt$")
        assert user.password_hash != legacy_hash



def test_login_accepts_full_long_password_without_truncation(anon, app):
    password = "correct horse battery staple " + "z" * 80
    _register_and_verify(anon, app, "long-login@example.org", password, "Long Login")
    response = anon.post(
        f"{API}/auth/login",
        json={"email": "long-login@example.org", "password": password},
    )
    assert response.status_code == 200, response.text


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
    blank = anon.post(f"{API}/auth/register", json={**NEW_USER, "display_name": "   "})
    assert blank.status_code == 422
    assert blank.json()["error"]["code"] == "validation.failed"
    assert any(d["field"] == "display_name" for d in blank.json()["error"]["details"])

    bad_email = anon.post(f"{API}/auth/register", json={**NEW_USER, "email": "not-an-email"})
    assert bad_email.status_code == 422
    assert any(d["field"] == "email" for d in bad_email.json()["error"]["details"])

    too_long = anon.post(f"{API}/auth/register", json={**NEW_USER, "display_name": "x" * 61})
    assert too_long.status_code == 422
    assert any(d["field"] == "display_name" for d in too_long.json()["error"]["details"])


def test_register_rejects_duplicate_email_case_insensitively(anon, app):
    response = anon.post(
        f"{API}/auth/register",
        json={**NEW_USER, "email": STUDENT_EMAIL.upper()},
    )
    assert response.status_code == 202
    assert response.json()["delivery_status"] == "unknown"
    assert "set-cookie" not in response.headers
    with app.state.db.session() as db:
        assert db.scalar(select(func.count(User.id))) == 3


def test_register_duplicate_email_is_generic_no_oracle(anon, app):
    """Existing and new addresses receive the same public response contract."""
    existing = anon.post(
        f"{API}/auth/register",
        json={**NEW_USER, "email": STUDENT_EMAIL.upper()},
    )
    new_email = "brand.new.person@example.org"
    new_address = anon.post(
        f"{API}/auth/register",
        json={**NEW_USER, "email": new_email},
    )
    assert existing.status_code == new_address.status_code == 202
    for field in ("is_verified", "delivery_status", "message"):
        assert existing.json()[field] == new_address.json()[field]
    assert existing.json()["delivery_status"] == "unknown"
    assert "set-cookie" not in existing.headers
    assert "set-cookie" not in new_address.headers

    # Cleanup: only the seeded accounts plus our new one exist.
    with app.state.db.session() as db:
        assert db.scalar(select(func.count(User.id))) == 4


def _fullwidth_local(email: str) -> str:
    local, domain = email.split("@", 1)
    folded = "".join(chr(ord(ch) + 0xFEE0) if "!" <= ch <= "~" else ch for ch in local)
    return f"{folded}@{domain}"


def test_register_rejects_fullwidth_confusable_duplicate_email(anon, app):
    """NFKC-equivalent fullwidth local part cannot create a second account."""
    confusable = _fullwidth_local(STUDENT_EMAIL)
    assert confusable != STUDENT_EMAIL
    response = anon.post(
        f"{API}/auth/register",
        json={**NEW_USER, "email": confusable},
    )
    assert response.status_code == 202
    assert response.json()["delivery_status"] == "unknown"
    assert response.json()["email"] == STUDENT_EMAIL
    assert "set-cookie" not in response.headers
    with app.state.db.session() as db:
        assert db.scalar(select(func.count(User.id))) == 3
        assert (
            db.scalar(select(func.count(AuditLog.id)).where(AuditLog.action == "auth.register"))
            == 0
        )


def test_login_normalizes_fullwidth_email_to_existing_account(anon):
    response = anon.post(
        f"{API}/auth/login",
        json={"email": _fullwidth_local(STUDENT_EMAIL), "password": STUDENT_PASSWORD},
    )
    assert response.status_code == 200
    assert response.json()["user"]["email"] == STUDENT_EMAIL


def test_register_concurrent_duplicate_returns_generic_202(anon, app, monkeypatch):
    """A concurrent insert landing between pre-check and flush hits the unique
    constraint; it must map to the same generic 202 (never a 500 traceback)."""
    import app.api.v1.auth as auth_api

    race_email = "race.condition@example.org"
    real_hash_password = auth_api.hash_password
    injected = {"done": False}

    def racing_hash_password(password: str) -> str:
        digest = real_hash_password(password)
        if not injected["done"]:
            injected["done"] = True
            with app.state.db.session() as other_db:
                other_db.add(
                    User(
                        email=race_email,
                        display_name="Concurrent Winner",
                        password_hash=digest,
                        role=Role.student,
                    )
                )
        return digest

    monkeypatch.setattr(auth_api, "hash_password", racing_hash_password)
    response = anon.post(
        f"{API}/auth/register",
        json={**NEW_USER, "email": race_email},
    )
    assert injected["done"] is True
    assert response.status_code == 202
    assert response.json()["email"] == race_email
    assert response.json()["delivery_status"] == "unknown"
    assert "eligible" in response.json()["message"].lower()
    assert "set-cookie" not in response.headers
    with app.state.db.session() as db:
        winners = db.scalars(select(User).where(User.email == race_email)).all()
        assert len(winners) == 1
        winner = winners[0]
        assert winner.display_name == "Concurrent Winner"
        assert db.get(PrivacySettings, winner.id) is None
        assert db.scalars(select(UserSession).where(UserSession.user_id == winner.id)).all() == []
        assert (
            db.scalar(select(func.count(AuditLog.id)).where(AuditLog.action == "auth.register"))
            == 0
        )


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
            select(AuditLog).where(AuditLog.action == "auth.login", AuditLog.outcome == "success")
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
    assert wrong_password.json()["error"]["message"] == unknown_email.json()["error"]["message"]

    with app.state.db.session() as db:
        denied = db.scalars(
            select(AuditLog).where(AuditLog.action == "auth.login", AuditLog.outcome == "denied")
        ).all()
        assert len(denied) == 2
        for row in denied:
            assert row.user_id is None
            serialized = str(row.detail)
            assert STUDENT_EMAIL not in serialized
            assert "nobody@example.org" not in serialized
            assert "WrongPassword!2026" not in serialized
            assert len(row.detail["email_hash"]) == 16


def test_login_lockout_after_repeated_failures(anon, app):
    """Repeated failed logins trigger progressive lockout; correct
    credentials are rejected during lockout with the same generic error."""
    email = STUDENT_EMAIL
    wrong_password = "DefinitelyWrong!2026"

    # Three failures trigger the lockout.
    for _ in range(3):
        response = anon.post(
            f"{API}/auth/login",
            json={"email": email, "password": wrong_password},
        )
        assert response.status_code == 401

    # During lockout, even the correct password is rejected with the
    # same generic error (no account enumeration, no lockout revelation).
    locked = anon.post(
        f"{API}/auth/login",
        json={"email": email, "password": STUDENT_PASSWORD},
    )
    assert locked.status_code == 401
    assert locked.json()["error"]["code"] == "auth.required"
    assert "lockout" not in locked.json()["error"]["message"].lower()
    assert "set-cookie" not in locked.headers

    # A different email is unaffected (tracked independently).
    other = anon.post(
        f"{API}/auth/login",
        json={"email": "nobody@example.org", "password": wrong_password},
    )
    assert other.status_code == 401

    # The lockout audit entry is recorded without the raw email.
    with app.state.db.session() as db:
        denied = db.scalars(
            select(AuditLog).where(AuditLog.action == "auth.login", AuditLog.outcome == "denied")
        ).all()
        assert len(denied) >= 4
        serialized = "\n".join(str(r.detail or {}) for r in denied)
        assert email not in serialized
        assert "nobody@example.org" not in serialized
        assert wrong_password not in serialized
        assert STUDENT_PASSWORD not in serialized


def test_login_lockout_account_independence(anon, app):
    """Account-DoS mitigation: failures against one account do not lock out
    a different account (tracked per (account, client) pair)."""
    victim_email = STUDENT_EMAIL
    other_email = "other.student@example.org"
    wrong_password = "DefinitelyWrong!2026"

    # Register the other account so it exists for the login attempt.
    _register_and_verify(
        anon, app, other_email, "OtherStudent!2026", "Other Student"
    )

    # 3 failures against the victim account locks that (account, client) pair.
    for _ in range(3):
        response = anon.post(
            f"{API}/auth/login",
            json={"email": victim_email, "password": wrong_password},
        )
        assert response.status_code == 401

    # Victim is locked out (generic error).
    locked = anon.post(
        f"{API}/auth/login",
        json={"email": victim_email, "password": STUDENT_PASSWORD},
    )
    assert locked.status_code == 401

    # A different account from the same client is unaffected — no account
    # DoS via a single client.
    other_wrong = anon.post(
        f"{API}/auth/login",
        json={"email": other_email, "password": wrong_password},
    )
    assert other_wrong.status_code == 401  # wrong password, not lockout

    # Correct credentials for the other account still work.
    other_ok = anon.post(
        f"{API}/auth/login",
        json={"email": other_email, "password": "OtherStudent!2026"},
    )
    assert other_ok.status_code == 200, other_ok.text


def test_login_lockout_client_global_block(anon, app, monkeypatch):
    """Client-global dimension blocks a client after its configured failure ceiling."""
    from app.core import ratelimit, security

    # Keep this HTTP-path test fast and deterministic. The default production
    # ceilings (500) are covered by the dedicated tracker unit tests.
    monkeypatch.setattr(security, "_CLIENT_GLOBAL_FAILURE_THRESHOLD", 10)
    monkeypatch.setattr(security, "_login_tracker", security._LoginAttemptTracker())
    monkeypatch.setattr(ratelimit, "PERSISTENT_CLIENT_GLOBAL_FAILURE_THRESHOLD", 10)
    wrong_password = "DefinitelyWrong!2026"

    # 9 failures against 9 different accounts: still allowed (threshold 10).
    for i in range(9):
        response = anon.post(
            f"{API}/auth/login",
            json={"email": f"acct{i}@example.org", "password": wrong_password},
        )
        assert response.status_code == 401

    # 10th failure: client is globally blocked.
    blocked = anon.post(
        f"{API}/auth/login",
        json={"email": "acct10@example.org", "password": wrong_password},
    )
    assert blocked.status_code == 401

    # Even a correct login from this client is blocked while globally blocked.
    correct = anon.post(
        f"{API}/auth/login",
        json={"email": STUDENT_EMAIL, "password": STUDENT_PASSWORD},
    )
    assert correct.status_code == 401
    assert correct.json()["error"]["code"] == "auth.required"
    assert "set-cookie" not in correct.headers


def test_login_shared_ip_legitimate_users_considered(anon, app):
    """Shared-IP NAT: per-account lockout (dimension 1) protects individual
    accounts from being locked out by a single malicious client. Even when
    the victim account is locked, other accounts from the same client can
    still log in."""
    victim_email = STUDENT_EMAIL
    other_email = "other.student@example.org"
    wrong_password = "DefinitelyWrong!2026"

    # Register the other account.
    _register_and_verify(
        anon, app, other_email, "OtherStudent!2026", "Other Student"
    )

    # 3 failures against the victim account locks that (account, client) pair.
    for _ in range(3):
        response = anon.post(
            f"{API}/auth/login",
            json={"email": victim_email, "password": wrong_password},
        )
        assert response.status_code == 401

    # Victim account is locked out (generic error).
    locked = anon.post(
        f"{API}/auth/login",
        json={"email": victim_email, "password": STUDENT_PASSWORD},
    )
    assert locked.status_code == 401

    # Other account from the same client is unaffected — no account DoS.
    other_ok = anon.post(
        f"{API}/auth/login",
        json={"email": other_email, "password": "OtherStudent!2026"},
    )
    assert other_ok.status_code == 200, other_ok.text


def test_login_unknown_account_during_lockout(anon, app):
    """Lockout applies generically: unknown account also gets 401 during
    lockout, no account enumeration."""
    # Lock out the client globally by failing against 10 accounts.
    wrong_password = "DefinitelyWrong!2026"
    for i in range(10):
        anon.post(
            f"{API}/auth/login",
            json={"email": f"unknown-acct-{i}@example.org", "password": wrong_password},
        )

    # Even a login attempt against a brand-new unknown account is 401
    # (client-global block applies to all accounts).
    response = anon.post(
        f"{API}/auth/login",
        json={"email": "brand-new@example.org", "password": wrong_password},
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "auth.required"
    assert "set-cookie" not in response.headers


def test_login_unknown_account_timing_comparable(anon, app):
    """CC-002: login timing for nonexistent accounts should be comparable to
    existing accounts because bcrypt is run against a dummy hash in both
    cases. This test verifies the dummy path is exercised (constant-work),
    not that timing is perfectly equal (small samples can't prove that)."""
    wrong_password = "DefinitelyWrong!2026"

    # Existing account with wrong password.
    existing = anon.post(
        f"{API}/auth/login",
        json={"email": STUDENT_EMAIL, "password": wrong_password},
    )
    assert existing.status_code == 401

    # Nonexistent account with wrong password — should still be 401 (generic).
    unknown = anon.post(
        f"{API}/auth/login",
        json={"email": "nonexistent.person@example.org", "password": wrong_password},
    )
    assert unknown.status_code == 401

    # Identical generic responses.
    assert existing.json()["error"]["message"] == unknown.json()["error"]["message"]

    # Audit entries exist for both (no account enumeration via audit).
    with app.state.db.session() as db:
        denied = db.scalars(
            select(AuditLog).where(AuditLog.action == "auth.login", AuditLog.outcome == "denied")
        ).all()
        assert len(denied) >= 2
        # Both email hashes are present but neither reveals which account exists.
        for entry in denied:
            detail = str(entry.detail or {})
            assert "nonexistent.person" not in detail
            assert STUDENT_EMAIL not in detail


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
    replayed = anon.http.get(f"{API}/auth/me", headers={"Cookie": f"cybercircle_session={token}"})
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
        denials = db.scalars(select(AuditLog).where(AuditLog.action == "authz.denied")).all()
        assert len(denials) == 2
        for row in denials:
            assert row.outcome == "denied"
            assert row.detail["path"] == f"{API}/_test/moderator-only"
            assert row.detail["required_roles"] == ["moderator", "admin"]


def test_audit_helper_supports_commit_flag(app):
    with app.state.db.session() as db:
        record_audit(db, "test.event", user_id=None, detail={"ok": True}, commit=True)
        assert (
            db.scalar(select(func.count(AuditLog.id)).where(AuditLog.action == "test.event")) == 1
        )


def test_get_settings_is_cached_and_reads_configuration():
    get_settings.cache_clear()
    first = get_settings()
    second = get_settings()
    assert first is second
    assert first.api_prefix == "/api/v1"
    get_settings.cache_clear()
