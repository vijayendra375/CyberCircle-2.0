"""Tests for the secret-safe deployment preflight."""
from scripts.preflight import inspect_environment


def test_preflight_never_returns_secret_values():
    env = {
        "ENVIRONMENT": "production",
        "DATABASE_URL": "postgresql://user:top-secret@db.example.test:5432/app",
        "SECRET_KEY": "never-print-this-secret-value-123456789",
        "CORS_ORIGINS": "https://cybercircle.example",
    }
    checks, failed = inspect_environment(env)
    assert failed is False
    assert all(len(item) == 3 for item in checks)
    assert "top-secret" not in repr(checks)
    assert "never-print-this-secret-value" not in repr(checks)


def test_release_preflight_requires_complete_smtp_configuration():
    env = {
        "ENVIRONMENT": "production",
        "DATABASE_URL": "postgresql://user:password@db.example.test:5432/app",
        "SECRET_KEY": "s" * 48,
        "CORS_ORIGINS": "https://cybercircle.example",
    }
    _, failed = inspect_environment(env, release=True)
    assert failed is True
    env.update({
        "SMTP_HOST": "smtp.example.test",
        "SMTP_PORT": "587",
        "SMTP_USER": "user",
        "SMTP_PASSWORD": "password",
        "SMTP_FROM": "noreply@example.test",
    })
    _, failed = inspect_environment(env, release=True)
    assert failed is False


def test_frontend_preflight_requires_proxy_and_https_api_base():
    env = {
        "NEXT_PUBLIC_API_PROXY": "true",
        "NEXT_PUBLIC_API_BASE_URL": "https://api.cybercircle.example/api/v1",
    }
    _, failed = inspect_environment(env, frontend=True)
    assert failed is False
    env["NEXT_PUBLIC_API_BASE_URL"] = "http://api.cybercircle.example/api/v1"
    _, failed = inspect_environment(env, frontend=True)
    assert failed is True
