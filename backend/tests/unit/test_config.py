"""Unit tests: production SECRET_KEY validation (security hardening).

Development and test environments must keep working with defaults; only
production is gated. The error message must never contain the key itself.
"""

import pytest
from app.core.config import Settings
from pydantic import ValidationError


def test_development_allows_the_default_secret_key(tmp_path, monkeypatch):
    # Hermetic: no project .env in scope, no inherited SECRET_KEY variable.
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("SECRET_KEY", raising=False)
    settings = Settings(environment="development")
    assert settings.secret_key  # unchanged default; local dev unbroken


def test_test_environment_allows_its_own_secret():
    settings = Settings(
        environment="test", secret_key="test-secret-key-not-for-production"
    )
    assert settings.is_production is False


def test_production_rejects_the_default_secret_key(tmp_path, monkeypatch):
    # Hermetic: the project .env (which may define SECRET_KEY) must not leak
    # into this test — we are verifying the shipped DEFAULT is refused.
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(ValidationError) as excinfo:
        Settings(environment="production")
    # The message must be actionable but never disclose the key value.
    message = str(excinfo.value)
    assert "SECRET_KEY" in message
    assert "insecure-development-key-change-me" not in message


def test_production_rejects_a_weak_custom_secret():
    with pytest.raises(ValidationError):
        Settings(environment="production", secret_key="short-but-not-empty")


def test_production_rejects_an_empty_secret():
    with pytest.raises(ValidationError):
        Settings(environment="production", secret_key="   ")


def test_production_accepts_a_strong_unique_secret():
    settings = Settings(environment="production", secret_key="x" * 48)
    assert settings.is_production is True


def test_production_forces_the_secure_cookie_flag(tmp_path, monkeypatch):
    """H3: the session cookie is Secure in production even if the operator
    forgot to set SESSION_COOKIE_SECURE (localhost dev stays insecure)."""
    monkeypatch.chdir(tmp_path)
    settings = Settings(
        environment="production",
        secret_key="x" * 48,
        session_cookie_secure=False,
    )
    assert settings.session_cookie_secure is True


def test_development_keeps_the_insecure_cookie_flag(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    settings = Settings(
        environment="development",
        session_cookie_secure=False,
    )
    assert settings.session_cookie_secure is False