"""Unit tests: production SECRET_KEY validation (security hardening).

Development and test environments must keep working with defaults; only
production is gated. The error message must never contain the key itself.
"""

import pytest

from app.core.config import Settings
from pydantic import ValidationError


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
    with pytest.raises(ValidationError) as excinfo:
        Settings(environment="production")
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
    settings = Settings(environment="production", secret_key="x" * 48, database_url=PRODUCTION_DATABASE, cors_origins=PRODUCTION_CORS)
    assert settings.is_production is True


def test_production_forces_the_secure_cookie_flag(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    settings = Settings(
        environment="production",
        secret_key="x" * 48,
        database_url=PRODUCTION_DATABASE,
        cors_origins=PRODUCTION_CORS,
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


def test_vercel_preview_requires_isolated_database_secret_and_cors(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("VERCEL_ENV", "preview")
    monkeypatch.delenv("PREVIEW_DATABASE_URL", raising=False)
    monkeypatch.delenv("PREVIEW_SECRET_KEY", raising=False)
    monkeypatch.delenv("PREVIEW_CORS_ORIGINS", raising=False)
    with pytest.raises(ValidationError, match="PREVIEW_DATABASE_URL"):
        Settings()


def test_vercel_preview_uses_isolated_data_and_never_inherits_prod_secrets(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("VERCEL_ENV", "preview")
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("DATABASE_URL", "postgresql://production.example/app")
    monkeypatch.setenv("SECRET_KEY", "production-secret-" + "p" * 40)
    monkeypatch.setenv("SMTP_HOST", "production-smtp.example")
    monkeypatch.setenv("SMTP_PASSWORD", "production-mail-password")
    monkeypatch.setenv("GROQ_API_KEY", "production-groq-key")
    monkeypatch.setenv("PREVIEW_DATABASE_URL", "postgresql://preview.example/app")
    monkeypatch.setenv("PREVIEW_SECRET_KEY", "preview-secret-" + "v" * 40)
    monkeypatch.setenv("PREVIEW_CORS_ORIGINS", "https://preview.cybercircle.example")
    monkeypatch.delenv("PREVIEW_SMTP_HOST", raising=False)
    monkeypatch.delenv("PREVIEW_SMTP_PASSWORD", raising=False)
    monkeypatch.delenv("PREVIEW_GROQ_API_KEY", raising=False)

    settings = Settings()
    assert settings.environment == "preview"
    assert settings.database_url == "postgresql://preview.example/app"
    assert settings.secret_key.startswith("preview-secret-")
    assert settings.cors_origins == "https://preview.cybercircle.example"
    assert settings.smtp_host == ""
    assert settings.smtp_password == ""
    assert settings.groq_api_key == ""
    assert settings.session_cookie_secure is True


def test_vercel_preview_rejects_same_database_url(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("VERCEL_ENV", "preview")
    monkeypatch.setenv("DATABASE_URL", "postgresql://same.example/app")
    monkeypatch.setenv("PREVIEW_DATABASE_URL", "postgresql://same.example/app")
    monkeypatch.setenv("PREVIEW_SECRET_KEY", "preview-secret-" + "v" * 40)
    monkeypatch.setenv("PREVIEW_CORS_ORIGINS", "https://preview.cybercircle.example")
    with pytest.raises(ValidationError, match="different database"):
        Settings()


def test_vercel_preview_rejects_same_database_with_different_credentials_and_driver(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("VERCEL_ENV", "preview")
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql://production_user:production_password@db.example:5432/cybercircle",
    )
    monkeypatch.setenv(
        "PREVIEW_DATABASE_URL",
        "postgresql+psycopg2://preview_user:other_password@DB.EXAMPLE:5432/cybercircle?sslmode=require",
    )
    monkeypatch.setenv("PREVIEW_SECRET_KEY", "preview-secret-" + "v" * 40)
    monkeypatch.setenv("PREVIEW_CORS_ORIGINS", "https://preview.cybercircle.example")
    with pytest.raises(ValidationError, match="different database"):
        Settings()


def test_vercel_preview_rejects_malformed_database_url(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("VERCEL_ENV", "preview")
    monkeypatch.setenv("DATABASE_URL", "postgresql://production.example/app")
    monkeypatch.setenv("PREVIEW_DATABASE_URL", "not a valid database URL")
    monkeypatch.setenv("PREVIEW_SECRET_KEY", "preview-secret-" + "v" * 40)
    monkeypatch.setenv("PREVIEW_CORS_ORIGINS", "https://preview.cybercircle.example")
    with pytest.raises(ValidationError, match="valid SQLAlchemy URLs"):
        Settings()


def test_vercel_production_enforces_production_mode_without_environment_override(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    monkeypatch.delenv("VERCEL_ENV", raising=False)

    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(vercel_env="production")

    settings = Settings(
        vercel_env="production",
        secret_key="vercel-production-secret-" + "x" * 32,
        database_url=PRODUCTION_DATABASE,
        cors_origins=PRODUCTION_CORS,
        session_cookie_secure=False,
    )
    assert settings.environment == "production"
    assert settings.is_production is True
    assert settings.session_cookie_secure is True



def test_trusted_proxy_cidrs_must_be_valid_networks():
    with pytest.raises(ValidationError, match="TRUSTED_PROXY_CIDRS"):
        Settings(environment="test", trusted_proxy_cidrs="10.0.0.0/8,not-a-network")


def test_trusted_proxy_cidrs_accept_multiple_ipv4_and_ipv6_networks():
    settings = Settings(
        environment="test",
        trusted_proxy_cidrs="10.0.0.0/8,2001:db8::/32",
    )
    assert settings.trusted_proxy_cidrs == "10.0.0.0/8,2001:db8::/32"



def test_request_body_limit_is_bounded():
    with pytest.raises(ValidationError):
        Settings(environment="test", max_request_body_bytes=1024)
    with pytest.raises(ValidationError):
        Settings(environment="test", max_request_body_bytes=2_000_000)
    assert Settings(environment="test", max_request_body_bytes=65536).max_request_body_bytes == 65536


def test_production_rejects_default_sqlite_database():
    with pytest.raises(ValidationError, match="DATABASE_URL must target a PostgreSQL"):
        Settings(
            environment="production",
            secret_key="production-secret-" + "x" * 40,
            cors_origins=PRODUCTION_CORS,
        )


def test_production_rejects_http_or_localhost_cors_origins():
    for origin in ("http://cybercircle.example", "https://localhost:3000"):
        with pytest.raises(ValidationError, match="CORS_ORIGINS"):
            Settings(
                environment="production",
                secret_key="production-secret-" + "x" * 40,
                database_url=PRODUCTION_DATABASE,
                cors_origins=origin,
            )


def test_production_accepts_postgres_and_https_frontend_origin():
    settings = Settings(
        environment="production",
        secret_key="production-secret-" + "x" * 40,
        database_url=PRODUCTION_DATABASE,
        cors_origins=PRODUCTION_CORS,
    )
    assert settings.is_production
