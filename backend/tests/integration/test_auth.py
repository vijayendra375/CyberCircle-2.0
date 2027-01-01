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
    assert login.status_code == 200, l¶»§q«^