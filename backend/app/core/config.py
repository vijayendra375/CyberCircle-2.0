"""Application settings loaded from environment variables / .env (server-side only)."""

import ipaddress
from functools import lru_cache
from urllib.parse import urlsplit

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

# Keys that must never be accepted in production (the shipped development
# default and other well-known placeholders). Compared case-insensitively;
# the values themselves are never logged or echoed.
_INSECURE_SECRET_KEYS = frozenset(
    {
        "insecure-development-key-change-me",
        "changeme",
        "change-me",
        "secret",
        "test-secret-key-not-for-production",
    }
)
_MIN_SECRET_LENGTH = 32


def _same_database_target(first: str, second: str) -> bool:
    """Compare database identity without credentials or query-string aliases.

    Different usernames, passwords, driver names, or URL query parameters do
    not make two URLs safe to use for isolated environments.
    """
    left = make_url(first)
    right = make_url(second)
    left_driver = left.drivername.split("+", maxsplit=1)[0].lower()
    right_driver = right.drivername.split("+", maxsplit=1)[0].lower()
    return (
        left_driver == right_driver
        and (left.host or "").lower() == (right.host or "").lower()
        and left.port == right.port
        and left.database == right.database
    )


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "CyberCircle 2.0 API"
    version: str = "0.1.0"
    environment: str = "development"  # development | test | preview | production
    vercel_env: str = ""
    preview_database_url: str = ""
    preview_secret_key: str = ""
    preview_cors_origins: str = ""
    preview_groq_api_key: str = ""
    preview_smtp_host: str = ""
    preview_smtp_port: int = 587
    preview_smtp_user: str = ""
    preview_smtp_password: str = ""
    preview_smtp_from: str = ""
    preview_smtp_use_tls: bool = True
    api_prefix: str = "/api/v1"
    database_url: str = "sqlite:///./cybercircle.db"
    # Alembic-only owner connection. Runtime requests always use DATABASE_URL.
    migration_database_url: str = ""

    # Signs internal tokens; must be replaced in any real deployment.
    secret_key: str = "insecure-development-key-change-me"

    cors_origins: str = "http://localhost:3000"

    session_cookie_name: str = "cybercircle_session"
    session_cookie_secure: bool = False
    session_idle_minutes: int = 1440  # 24 h idle timeout
    session_absolute_days: int = 7

    rate_limit_enabled: bool = True
    rate_limit_auth_per_minute: int = 300
    rate_limit_scan_per_minute: int = 30
    rate_limit_community_per_minute: int = 10
    rate_limit_quiz_per_minute: int = 60
    rate_limit_privacy_per_minute: int = 5
    max_request_body_bytes: int = Field(default=131072, ge=4096, le=1048576)

    # Groq AI — optional. Empty key => deterministic fallbacks only.
    groq_api_key: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_model: str = ""
    groq_timeout_s: float = 10.0
    groq_max_retries: int = 1
    groq_classification_model: str = "openai/gpt-oss-20b"
    ai_classification_daily_limit: int = 100
    ai_classification_minute_limit: int = 8
    ai_classification_user_hourly_limit: int = 10

    # AI reliability guards (H2): process-lifetime quota caps for the
    # optional explainer. Reaching a cap falls back to the deterministic
    # explanation with ai_status=failed (mapping documented in DECISIONS).
    ai_daily_request_limit: int = 200
    ai_user_hourly_limit: int = 20

    # Forwarded client IPs are trusted only behind explicitly listed proxy
    # networks. Empty by default: ignore X-Forwarded-For entirely.
    trusted_proxy_cidrs: str = ""

    @model_validator(mode="after")
    def _validate_trusted_proxy_cidrs(self) -> "Settings":
        try:
            for value in self.trusted_proxy_cidrs.split(","):
                if value.strip():
                    ipaddress.ip_network(value.strip(), strict=False)
        except ValueError:
            raise ValueError("TRUSTED_PROXY_CIDRS must contain valid IP networks") from None
        return self

    # --- Email delivery (server-side only; OPTIONAL — app must work without it) ---
    # When SMTP_HOST is empty, delivery is an honest no-op and accounts remain
    # pending verification until an operator configures a provider. Credentials
    # come from environment variables only — never hardcoded.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "noreply@localhost"
    smtp_use_tls: bool = True

    # Optional reputation service — metadata only, never fetches submitted URLs.
    reputation_api_key: str = ""
    reputation_api_base: str = ""

    # Phase 5 threat feeds — configured only after terms/quota verification.
    threat_feed_urls: str = ""
    threat_intel_cache_ttl_minutes: int = 360

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    @model_validator(mode="after")
    def _isolate_vercel_preview(self) -> "Settings":
        """Derive deployment security mode from Vercel runtime environment."""
        vercel_environment = self.vercel_env.strip().lower()
        if vercel_environment == "production":
            # A missing or misconfigured ENVIRONMENT must not boot production
            # with development defaults when Vercel identifies this as prod.
            self.environment = "production"
            return self
        if vercel_environment != "preview":
            return self
        required = {
            "PREVIEW_DATABASE_URL": self.preview_database_url.strip(),
            "PREVIEW_SECRET_KEY": self.preview_secret_key.strip(),
            "PREVIEW_CORS_ORIGINS": self.preview_cors_origins.strip(),
        }
        missing = [name for name, value in required.items() if not value]
        if missing:
            raise ValueError("Vercel preview requires isolated settings: " + ", ".join(missing))
        try:
            same_database = _same_database_target(
                self.preview_database_url.strip(), self.database_url.strip()
            )
        except (ArgumentError, ValueError, TypeError):
            raise ValueError("Vercel preview database URLs must be valid SQLAlchemy URLs") from None
        if same_database:
            raise ValueError(
                "PREVIEW_DATABASE_URL must target a different database from DATABASE_URL"
            )
        if len(self.preview_secret_key.strip()) < _MIN_SECRET_LENGTH:
            raise ValueError("PREVIEW_SECRET_KEY must be at least 32 characters")
        self.environment = "preview"
        self.database_url = self.preview_database_url.strip()
        self.secret_key = self.preview_secret_key
        self.cors_origins = self.preview_cors_origins
        # Optional integrations are isolated too: absent preview credentials
        # disable the integration rather than reusing production credentials.
        self.groq_api_key = self.preview_groq_api_key
        self.smtp_host = self.preview_smtp_host
        self.smtp_port = self.preview_smtp_port
        self.smtp_user = self.preview_smtp_user
        self.smtp_password = self.preview_smtp_password
        self.smtp_from = self.preview_smtp_from or "noreply@localhost"
        self.smtp_use_tls = self.preview_smtp_use_tls
        return self

    @model_validator(mode="after")
    def _force_secure_cookie_in_production(self) -> "Settings":
        """Session cookies must be Secure in production (H3).

        The flag is forced rather than refused: a deployment that reaches
        production without SESSION_COOKIE_SECURE=true set is exactly the
        case this guard exists for. Development and tests are unaffected.
        """
        if self.environment.lower() in {"production", "preview"}:
            self.session_cookie_secure = True
        return self

    @model_validator(mode="after")
    def _reject_insecure_production_secret(self) -> "Settings":
        """Refuse to run in production with a default/weak SECRET_KEY."""
        if not self.is_production:
            return self
        key = self.secret_key.strip()
        if not key or key.lower() in _INSECURE_SECRET_KEYS or len(key) < _MIN_SECRET_LENGTH:
            raise ValueError(
                "Refusing to start in production with the default or a weak "
                f"SECRET_KEY (minimum {_MIN_SECRET_LENGTH} characters). Set a "
                "strong, unique SECRET_KEY in the server environment."
            )
        return self

    @model_validator(mode="after")
    def _require_production_database_and_cors(self) -> "Settings":
        """Fail closed when production would otherwise boot with unsafe defaults."""
        if not self.is_production:
            return self
        try:
            database = make_url(self.database_url)
        except (ArgumentError, ValueError, TypeError):
            raise ValueError("DATABASE_URL must be a valid PostgreSQL SQLAlchemy URL in production") from None
        if (
            database.drivername.split("+", maxsplit=1)[0].lower() != "postgresql"
            or not database.host
            or not database.database
        ):
            raise ValueError("DATABASE_URL must target a PostgreSQL database in production")
        origins = self.cors_origin_list
        if not origins:
            raise ValueError("CORS_ORIGINS must contain at least one HTTPS frontend origin in production")
        for origin in origins:
            try:
                parsed_origin = urlsplit(origin)
            except ValueError:
                parsed_origin = None
            if (
                parsed_origin is None
                or parsed_origin.scheme != "https"
                or not parsed_origin.netloc
                or parsed_origin.hostname in {"localhost", "127.0.0.1", "::1"}
            ):
                raise ValueError("CORS_ORIGINS must contain only HTTPS origins in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
