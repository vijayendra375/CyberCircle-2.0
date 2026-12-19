"""Application settings loaded from environment variables / .env (server-side only)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "CyberCircle 2.0 API"
    version: str = "0.1.0"
    environment: str = "development"  # development | test | production
    api_prefix: str = "/api/v1"
    database_url: str = "sqlite:///./cybercircle.db"

    # Signs internal tokens; must be replaced in any real deployment.
    secret_key: str = "insecure-development-key-change-me"

    cors_origins: str = "http://localhost:3000"

    session_cookie_name: str = "cybercircle_session"
    session_cookie_secure: bool = False
    session_idle_minutes: int = 1440  # 24 h idle timeout
    session_absolute_days: int = 7

    rate_limit_enabled: bool = True
    rate_limit_auth_per_minute: int = 10
    rate_limit_scan_per_minute: int = 30
    rate_limit_community_per_minute: int = 10
    rate_limit_quiz_per_minute: int = 60

    # NVIDIA AI — optional. Empty key => deterministic fallbacks only.
    nvidia_api_key: str = ""
    nvidia_base_url: str = "https://integrate.api.nvidia.com/v1"
    nvidia_model: str = ""
    nvidia_timeout_s: float = 20.0
    nvidia_max_retries: int = 2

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


@lru_cache
def get_settings() -> Settings:
    return Settings()
