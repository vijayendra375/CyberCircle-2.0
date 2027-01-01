"""Password reset tests for privacy, expiry, one-time use and session revocation."""
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

import app.api.v1.auth as auth_api
from app.core.security import hash_token
from app.models.user import AuditLog, User, UserSession
from app.services.email import EmailSendResult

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
  ¶»§q«^