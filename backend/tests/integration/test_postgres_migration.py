"""PostgreSQL-only migration regression; enabled in CI with a disposable service DB."""

import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from app.core.config import get_settings
from app.core.ratelimit import persistent_hit

POSTGRES_TEST_URL = os.getenv("POSTGRES_TEST_URL")


@pytest.mark.skipif(not POSTGRES_TEST_URL, reason="POSTGRES_TEST_URL is only set in CI")
def test_populated_postgres_user_table_upgrades_to_email_verification(monkeypatch):
    """A legacy PostgreSQL user row must be backfilled as unverified."""
    url = POSTGRES_TEST_URL
    assert url is not None
    monkeypatch.setenv("DATABASE_URL", url)
    get_settings.cache_clear()
    backend_root = Path(__file__).resolve().parents[2]
    config = Config(str(backend_root / "alembic.ini"))
    config.set_main_option("script_location", str(backend_root / "alembic"))
    engine = None
    try:
        command.upgrade(config, "a1b2c3d4e5f6")
        engine = sa.create_engine(url)
        # Model Supabase's browser-facing database roles in disposable CI.
        # These roles must not receive direct table or sequence privileges.
        with engine.begin() as connection:
            for role in ("anon", "authenticated"):
                exists = connection.execute(
                    sa.text("SELECT 1 FROM pg_roles WHERE rolname = :role"),
                    {"role": role},
   ¶»§q«^