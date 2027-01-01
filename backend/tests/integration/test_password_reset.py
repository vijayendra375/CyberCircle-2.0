"""Password reset tests for privacy, expiry, one-time use and session revocation."""
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.core.security import hash_token
from app.models.user import AuditLog, User, UserSession
from app.services.email import EmailSendResult
import app.api.v1.auth as auth_api

API = "/api/v1"

class ResetSender:
    def __init__(self):
        self.token = None
        self.calls = 0
    def send_password_reset_email(self, to_email, token):
        self.token = token
        self.calls += 1
        return EmailSendResult(sent=True, provider="test", message="queued")
    def send_verification_email(self, to_email, token):
        return EmailSendResult(sent=False, provider="test", message="unused")

def test_reset_is_single_use_and_revokes_sessions(client, student, app, monkeypatch):
    sender = ResetSender()
    monkeypatch.setattr(auth_api, "_get_email_sender", lambda settings: sender)
    response = client.post(f"{API}/auth/password-reset/request", json={"email": student.user["email"]})
    assert response.status_code == 202
    assert response.json()["message"].startswith("If an eligible account exists")
    assert sender.calls == 1 and sender.token
    with app.state.db.session() as db:
        user = db.scalar(select(User).where(User.email == student.user["email"]))
        assert user.password_reset_token_hash == hash_token(sender.token)
        assert sender.token not in user.password_reset_token_hash
    completed = client.post(f"{API}/auth/password-reset/complete",
        json={"token": sender.token, "password": "Changed!Password2026"})
    assert completed.status_code == 200, completed.text
    assert student.get(f"{API}/auth/me").status_code == 401
    with app.state.db.session() as db:
        assert db.scalar(select(UserSession).where(UserSession.user_id == student.user["id"])) is None
    assert client.post(f"{API}/auth/password-reset/complete",
        json={"token": sender.token, "password": "ChangedAgain!2026"}).status_code == 401
    assert client.post(f"{API}/auth/login",
        json={"email": student.user["email"], "password": "Changed!Password2026"}).status_code == 200

def test_reset_request_does_not_enumerate_accounts(client):
    known = client.post(f"{API}/auth/password-reset/request", json={"email": "student@example.org"})
    unknown = client.post(f"{API}/auth/password-reset/request", json={"email": "unknown-person@example.org"})
    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json()

def test_expired_reset_token_is_rejected(client, student, app, monkeypatch):
    sender = ResetSender()
    monkeypatch.setattr(auth_api, "_get_email_sender", lambda settings: sender)
    assert client.post(f"{API}/auth/password-reset/request",
        json={"email": student.user["email"]}).status_code == 202
    with app.state.db.session() as db:
        user = db.scalar(select(User).where(User.email == student.user["email"]))
        user.password_reset_token_expires_at = datetime.now(UTC) - timedelta(minutes=1)
        db.commit()
    expired = client.post(f"{API}/auth/password-reset/complete",
        json={"token": sender.token, "password": "Changed!Password2026"})
    assert expired.status_code == 401

def test_email_provider_exception_keeps_reset_response_generic(client, student, app, monkeypatch):
    class BrokenSender:
        def send_password_reset_email(self, to_email, token):
            raise RuntimeError("provider internals must not reach the response")

    monkeypatch.setattr(auth_api, "_get_email_sender", lambda settings: BrokenSender())
    response = client.post(
        f"{API}/auth/password-reset/request",
        json={"email": student.user["email"]},
    )
    assert response.status_code == 202
    assert response.json()["message"].startswith("If an eligible account exists")
    with app.state.db.session() as db:
        delivery = db.scalar(
            select(AuditLog).where(AuditLog.action == "auth.password_reset.delivery")
        )
        assert delivery is not None
        assert delivery.detail == {"delivery_attempted": False, "provider": "unknown"}

