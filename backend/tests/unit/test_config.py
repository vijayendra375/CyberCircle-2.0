"""Unit tests: production SECRET_KEY validation (security hardening).

Development and test environments must keep working with defaults; only
production is gated. The error message must never contain the key itself.
"""

import pytest
from pydantic import ValidationError

from app.core.config import Settings

PRODUCTION_DATABASE = "postgresql://runtime:placeholder@db.example.test:5432/cybercircle"
PRODUCTION_CORS = "https://cybercircle.example"


def test_development_allows_the_default_secret_key(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("SECRET_KEY", raising=False)
    settings = Settings(environment="development")
    assert settings.secret_key


def test_test_environment_allows_its_own_secret():
    settings = Settings(
        environment="test", secret_key="test-secret-key-not-for-production"
    )
    assert settings.is_production is False

def test_runtime_and_migration_database_urls_are_separate():
    settings = Settings(
        environment="test",
        database_url="postgresql://runtime.example/cybercircle",
        migration_database_url="postgresql://owner.example/cybercircle",
    )
    assert settings.database_url == "postgresql://runtime.example/cybercircle"
    assert settings.migration_database_url == "postgresql://owner.example/cybercircle"



def test_production_rejects_the_default_secret_key(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.r¶»§q«^