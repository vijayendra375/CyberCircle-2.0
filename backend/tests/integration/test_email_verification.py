"""Integration tests for email ownership verification (Phase 2).

Covers: valid registration pending verification, unverified login rejection,
duplicate email, valid verification, expired token, reused token, invalid
token, resend rate limiting, verified-user login, verification across backend
restarts, and the honest pending state when no email provider is configured.

Registration returns HTTP 202 with is_verified=false and no session; a user
cannot access protected functionality until the single-use token is verified.
Tokens are delivered via a pluggable EmailSender; by default no provider is
configured so delivery is an honest no-op.
"""

from datetime import UTC, datetime, timedelta
import os
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from app import models  # noqa: F401  (registers tables)
from app.core.config import Settings
from app.db.base import Base
from app.db.seed import seed_database
from app.main import create_app
from app.models.user import AuditLog, User
from app.services.email import (
    EmailSender,
    EmailSendResult,
    NoopEmailSender,
    SmtpEmailSender,
    build_email_sender,
)
import app.api.v1.auth as auth_api

_DEFAULT_GET_EMAIL_SENDER = auth_api._get_email_sender

API = "/api/v1"
TEST_SECRET = "test-secret-key-not-for-production"


def _make_settings(database_url: str, **overrides) -> Settings:
    values = {
        "database_url": database_url,
        "environment": "test",
        "secret_key": TEST_SECRET,
        "rate_limit_enabled": False,
        "cors_origins": "http://localhost:3000",
        "session_cookie_secure": False,
        "groq_api_key": "",
        "groq_model": "",
        "groq_base_url": "https://provider.invalid/v1",
    }
    values.update(overrides)
    return Settings(**values)


class RecordingSender(EmailSender):
    """Captures the last token delivered (for assertion only, never logged)."""

    def __init__(self) -> None:
        self.last_token: str | None = None
        self.last_to: str | None = None
        self.calls = 0

    def send_verification_email(self, to_email: str, token: str) -> EmailSendResult:
        self.calls += 1
        self.last_token = token
        self.last_to = to_email
        return EmailSendResult(sent=True, provider="test", message="queued")


def _app_with_db(db_path: str, sender: EmailSender | None = None):
    application = create_app(_make_settings(f"sqlite:///{db_path}"))
    Base.metadata.create_all(application.state.db.engine)
    with application.state.db.session() as session:
        seed_database(session)
    application.state.db.dispose()

    application = create_app(_make_settings(f"sqlite:///{db_path}"))
    # Reset this module-level seam on every app build. Without restoring the
    # default, a sender injected by an earlier test leaks into later tests
    # that explicitly exercise the no-provider configuration.
    auth_api._get_email_sender = (
        (lambda settings: sender)
        if sender is not None
        else _DEFAULT_GET_EMAIL_SENDER
    )
    return application


def test_register_returns_pending_and_unverified_login_is_rejected(tmp_path):
    db_path = os.path.join(str(tmp_path), "reg.db")
    sender = RecordingSender()
    application = _app_with_db(db_path, sender)

    unique = f"{os.getpid()}-{uuid.uuid4().hex[:6]}"
    email = f"reg-{unique}@example.org"
    password = "registration passphrase 2026"

    with TestClient(application) as http:
        reg = http.post(
            f"{API}/auth/register",
            json={"email": email, "password": password, "display_name": "Reg User"},
        )
    assert reg.status_code == 202, reg.text
    body = reg.json()
    assert body["is_verified"] is False
    assert body["delivery_status"] == "unknown"
    assert "eligible" in body["message"].lower()
    assert "user" not in body  # no session for unverified accounts
    assert sender.calls == 1  # verification email queued
    assert sender.last_to == email
    with application.state.db.session() as db:
        delivery = db.scalar(select(AuditLog).where(AuditLog.action == "auth.verification_delivery"))
        assert delivery is not None
        assert delivery.detail == {"delivery_attempted": True, "provider": "test"}

    # Unverified login is rejected with a generic error.
    with TestClient(application) as http:
        login = http.post(
            f"{API}/auth/login", json={"email": email, "password": password}
        )
    assert login.status_code == 401
    assert login.json()["error"]["code"] == "auth.required"
    assert "set-cookie" not in login.headers

    application.state.db.dispose()


def test_duplicate_email_is_generic_202(tmp_path):
    db_path = os.path.join(str(tmp_path), "dup.db")
    sender = RecordingSender()
    application = _app_with_db(db_path, sender)

    email = f"dup-{os.getpid()}@example.org"
    password = "duplicate registration passphrase 2026"

    with TestClient(application) as http:
        first = http.post(
            f"{API}/auth/register",
            json={"email": email, "password": password, "display_name": "Dup User"},
        )
        # Duplicate registration (same canonical email).
        second = http.post(
            f"{API}/auth/register",
            json={"email": email.upper(), "password": password, "display_name": "Dup User 2"},
        )
    assert first.status_code == second.status_code == 202
    assert first.json() == second.json()
    assert sender.calls == 1  # duplicate does not trigger a second email
    assert "set-cookie" not in first.headers
    assert "set-cookie" not in second.headers
    application.state.db.dispose()


def test_valid_verification_then_login(tmp_path):
    db_path = os.path.join(str(tmp_path), "ver.db")
    sender = RecordingSender()
    application = _app_with_db(db_path, sender)

    email = f"ver-{os.getpid()}@example.org"
    password = "verification flow passphrase 2026"

    with TestClient(application) as http:
        reg = http.post(
            f"{API}/auth/register",
            json={"email": email, "password": password, "display_name": "Ver User"},
        )
        assert reg.status_code == 202

        # Capture the verification token delivered to the sender.
        token = sender.last_token
        assert token is not None

        # Verify the token.
        verify = http.post(f"{API}/auth/verify-email", json={"token": token})
        assert verify.status_code == 200, verify.text
        assert verify.json()["user"]["is_verified"] is True
        assert "set-cookie" in verify.headers

    # Token is single-use: reuse must fail.
    with TestClient(application) as http:
        reuse = http.post(f"{API}/auth/verify-email", json={"token": token})
    assert reuse.status_code == 401

    application.state.db.dispose()


def test_expired_token_is_rejected(tmp_path):
    db_path = os.path.join(str(tmp_path), "exp.db")
    sender = RecordingSender()
    application = _app_with_db(db_path, sender)

    email = f"exp-{os.getpid()}@example.org"
    password = "expiry verification passphrase 2026"

    with TestClient(application) as http:
        reg = http.post(
            f"{API}/auth/register",
            json={"email": email, "password": password, "display_name": "Exp User"},
        )
        assert reg.status_code == 202
        token = sender.last_token

    # Force expiry by mutating the stored row directly.
    with application.state.db.session() as db:
        user = db.scalar(select(User).where(User.email == email))
        user.verification_token_expires_at = datetime.now(UTC) - timedelta(hours=1)
        db.commit()
    application.state.db.dispose()

    application = _app_with_db(db_path, sender)
    with TestClient(application) as http:
        verify = http.post(f"{API}/auth/verify-email", json={"token": token})
    assert verify.status_code == 401
    assert verify.json()["error"]["code"] == "auth.required"
    application.state.db.dispose()


def test_invalid_token_is_rejected(tmp_path):
    db_path = os.path.join(str(tmp_path), "inv.db")
    application = _app_with_db(db_path)

    with TestClient(application) as http:
        verify = http.post(f"{API}/auth/verify-email", json={"token": "not-a-real-token"})
    assert verify.status_code == 401
    assert verify.json()["error"]["code"] == "auth.required"
    application.state.db.dispose()


def test_resend_verification(tmp_path):
    db_path = os.path.join(str(tmp_path), "resend.db")
    sender = RecordingSender()
    application = _app_with_db(db_path, sender)

    email = f"resend-{os.getpid()}@example.org"
    password = "ResendPass!2026"

    with TestClient(application) as http:
        reg = http.post(
            f"{API}/auth/register",
            json={"email": email, "password": password, "display_name": "Resend User"},
        )
        assert reg.status_code == 202
        first_token = sender.last_token

        # Resend (no provider configured -> still honest pending state).
        resend = http.post(
            f"{API}/auth/resend-verification", json={"email": email}
        )
        assert resend.status_code == 202, resend.text
        assert resend.json()["is_verified"] is False
        first_resend_token = sender.last_token
        assert first_resend_token != first_token

        # Immediate repeated requests receive the same generic response but
        # must not rotate the token or send another email during the cooldown.
        repeated = http.post(
            f"{API}/auth/resend-verification", json={"email": email}
        )
        assert repeated.status_code == 202
        assert repeated.json() == resend.json()
        assert sender.calls == 2  # registration + exactly one resend
        assert sender.last_token == first_resend_token

    # The new token differs from the registration token and remains usable.
    assert sender.last_token != first_token

    # New token verifies successfully.
    with TestClient(application) as http:
        verify = http.post(f"{API}/auth/verify-email", json={"token": sender.last_token})
    assert verify.status_code == 200
    application.state.db.dispose()


def test_verified_user_can_login_after_restart(tmp_path):
    """Register + verify, restart the backend (new app instance), then log in."""
    db_path = os.path.join(str(tmp_path), "restart.db")
    application = _app_with_db(db_path)

    email = f"rs-{os.getpid()}@example.org"
    password = "restart verification passphrase 2026"

    # Register + verify in the first app instance.
    sender = RecordingSender()
    import app.api.v1.auth as auth_api

    auth_api._get_email_sender = lambda settings: sender
    with TestClient(application) as http:
        reg = http.post(
            f"{API}/auth/register",
            json={"email": email, "password": password, "display_name": "Rs User"},
        )
        assert reg.status_code == 202
        token = sender.last_token

        verify = http.post(f"{API}/auth/verify-email", json={"token": token})
        assert verify.status_code == 200
    application.state.db.dispose()

    # Restart: new app instance, same database file.
    application = create_app(_make_settings(f"sqlite:///{db_path}"))
    auth_api._get_email_sender = lambda settings: sender
    with TestClient(application) as http:
        login = http.post(
            f"{API}/auth/login", json={"email": email, "password": password}
        )
    assert login.status_code == 200, login.text
    assert login.json()["user"]["is_verified"] is True
    application.state.db.dispose()


def test_resend_for_nonexistent_email_is_generic(tmp_path):
    """Resend returns the same generic response for an unknown email."""
    db_path = os.path.join(str(tmp_path), "none.db")
    application = _app_with_db(db_path)

    with TestClient(application) as http:
        resend = http.post(
            f"{API}/auth/resend-verification",
            json={"email": "nobody@example.org"},
        )
    assert resend.status_code == 202
    assert resend.json()["is_verified"] is False
    application.state.db.dispose()



class FailingSender(EmailSender):
    """Test sender that simulates a provider-side delivery failure."""

    def send_verification_email(self, to_email: str, token: str) -> EmailSendResult:
        return EmailSendResult(
            sent=False,
            provider="smtp",
            message="SMTP delivery failed.",
        )


def test_registration_reports_unavailable_when_no_email_provider_exists(tmp_path):
    db_path = os.path.join(str(tmp_path), "no-provider.db")
    application = _app_with_db(db_path)
    email = f"no-provider-{os.getpid()}@example.org"

    with TestClient(application) as http:
        response = http.post(
            f"{API}/auth/register",
            json={
                "email": email,
                "password": "NoProvider!2026",
                "display_name": "No Provider",
            },
        )

    assert response.status_code == 202
    body = response.json()
    assert body["delivery_status"] == "unknown"
    assert "eligible" in body["message"].lower()
    with application.state.db.session() as db:
        delivery = db.scalar(select(AuditLog).where(AuditLog.action == "auth.verification_delivery"))
        assert delivery is not None
        assert delivery.detail == {"delivery_attempted": False, "provider": "none"}
    application.state.db.dispose()


def test_registration_reports_provider_failure_truthfully(tmp_path):
    db_path = os.path.join(str(tmp_path), "provider-failed.db")
    application = _app_with_db(db_path, FailingSender())
    email = f"provider-failed-{os.getpid()}@example.org"

    with TestClient(application) as http:
        response = http.post(
            f"{API}/auth/register",
            json={
                "email": email,
                "password": "ProviderFailed!2026",
                "display_name": "Provider Failed",
            },
        )

    assert response.status_code == 202
    body = response.json()
    assert body["delivery_status"] == "unknown"
    assert "eligible" in body["message"].lower()
    with application.state.db.session() as db:
        delivery = db.scalar(select(AuditLog).where(AuditLog.action == "auth.verification_delivery"))
        assert delivery is not None
        assert delivery.detail == {"delivery_attempted": False, "provider": "smtp"}
    application.state.db.dispose()


def test_resend_response_does_not_disclose_verified_account_state(tmp_path):
    db_path = os.path.join(str(tmp_path), "resend-generic.db")
    application = _app_with_db(db_path)
    email = f"verified-resend-{os.getpid()}@example.org"

    with TestClient(application) as http:
        register = http.post(
            f"{API}/auth/register",
            json={
                "email": email,
                "password": "VerifiedResend!2026",
                "display_name": "Verified Resend",
            },
        )
        assert register.status_code == 202

    with application.state.db.session() as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        user.is_verified = True
        db.commit()

    with TestClient(application) as http:
        verified = http.post(f"{API}/auth/resend-verification", json={"email": email})
        unknown = http.post(
            f"{API}/auth/resend-verification",
            json={"email": f"unknown-{os.getpid()}@example.org"},
        )

    assert verified.status_code == unknown.status_code == 202
    assert verified.json()["is_verified"] is False
    assert verified.json()["delivery_status"] == "unknown"
    assert verified.json()["message"] == unknown.json()["message"]
    application.state.db.dispose()


def test_smtp_builder_rejects_partial_credentials_and_placeholder_sender():
    assert isinstance(
        build_email_sender(
            smtp_host="smtp.gmail.com",
            smtp_port=587,
            smtp_user="student@gmail.com",
            smtp_password="",
            smtp_from="student@gmail.com",
            smtp_use_tls=True,
        ),
        NoopEmailSender,
    )
    assert isinstance(
        build_email_sender(
            smtp_host="smtp.gmail.com",
            smtp_port=587,
            smtp_user="student@gmail.com",
            smtp_password="app-password",
            smtp_from="noreply@localhost",
            smtp_use_tls=True,
        ),
        NoopEmailSender,
    )


def test_smtp_sender_handles_network_errors_without_leaking_token(monkeypatch):
    import app.services.email as email_service

    def raise_network_error(*args, **kwargs):
        raise OSError("network details must not reach the response")

    monkeypatch.setattr(email_service.smtplib, "SMTP", raise_network_error)
    sender = SmtpEmailSender(
        host="smtp.example.org",
        port=587,
        user="user",
        password="password",
        from_address="noreply@example.org",
        use_tls=True,
    )

    result = sender.send_verification_email("student@example.org", "sensitive-token")

    assert result.sent is False
    assert result.provider == "smtp"
    assert "sensitive-token" not in result.message
    assert "network details" not in result.message

def test_email_provider_exception_keeps_registration_pending_response_generic(tmp_path):
    class BrokenSender(EmailSender):
        def send_verification_email(self, to_email: str, token: str) -> EmailSendResult:
            raise RuntimeError("provider internals must not reach the response")

        def send_password_reset_email(self, to_email: str, token: str) -> EmailSendResult:
            raise RuntimeError("provider internals must not reach the response")

    db_path = os.path.join(str(tmp_path), "provider-error.db")
    application = _app_with_db(db_path, BrokenSender())
    email = f"provider-{os.getpid()}@example.org"
    with TestClient(application) as http:
        response = http.post(
            f"{API}/auth/register",
            json={
                "email": email,
                "password": "provider failure passphrase 2026",
                "display_name": "Provider Test",
            },
        )
    assert response.status_code == 202
    assert response.json()["delivery_status"] == "unknown"
    assert "provider internals" not in response.text
    with application.state.db.session() as db:
        user = db.scalar(select(User).where(User.email == email))
        delivery = db.scalar(
            select(AuditLog).where(AuditLog.action == "auth.verification_delivery")
        )
        assert user is not None and user.is_verified is False
        assert delivery is not None
        assert delivery.detail == {"delivery_attempted": False, "provider": "unknown"}
    application.state.db.dispose()

