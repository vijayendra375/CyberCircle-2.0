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

import os
import uuid
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select

import app.api.v1.auth as auth_api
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

_DEFAULT_GET_EMAIL_SENDER = auth_api._get_email_sender

API = "/api/v1"
TEST_SECRET = "test-secret-key-not-for-production"


def _make_settings(database_url: str, **overrides) -> Settings:
    values = {
        "database_url": database_url,
        "environment": "test",
        "secret_key": T¶»§q«^