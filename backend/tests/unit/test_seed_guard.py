"""Unit tests: the demo seed refuses ENVIRONMENT=production (H3)."""

import sys

import pytest

from app.core.config import get_settings
from app.db.seed import main


def test_seed_refuses_production(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["seed"])  # no pytest args reach argparse
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("SECRET_KEY", "x" * 48)  # pass the prod key guard
    monkeypatch.setenv("DATABASE_URL", "postgresql://runtime:placeholder@db.example.test:5432/cybercircle")
    monkeypatch.setenv("CORS_ORIGINS", "https://cybercircle.example")
    get_settings.cache_clear()
    try:
        with pytest.raises(SystemExit) as excinfo:
            main()
        assert "production" in str(excinfo.value)
    finally:
        get_settings.cache_clear()


def test_seed_allowed_in_development(monkeypatch, tmp_path):
    """Sanity: development is not gated (uses a throwaway DB path)."""
    monkeypatch.setattr(sys, "argv", ["seed"])
    db_url = f"sqlite:///{(tmp_path / 'seed.db').as_posix()}"
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("DATABASE_URL", db_url)
    get_settings.cache_clear()
    try:
        # Build the schema first (unit tests do not run Alembic migrations).
        from app import models  # noqa: F401  (register tables)
        from app.db.base import Base, Database

        database = Database(db_url)
        Base.metadata.create_all(database.engine)
        database.dispose()

        main()  # must not raise
    finally:
        get_settings.cache_clear()