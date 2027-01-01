"""Tests: Alembic migrations build the same schema as the SQLAlchemy models."""

from pathlib import Path

import sqlalchemy as sa
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory

from app import models  # noqa: F401
from app.core.config import get_settings
from app.db.base import Base

BACKEND_ROOT = Path(__file__).resolve().parents[2]


def _alembic_config() -> Config:
    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    # Make paths independent of the current working directory.
    config.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    return config


def test_alembic_upgrade_head_matches_model_metadata(tmp_path, monkeypatch):
    db_path = tmp_path / "migrated.db"
    url = f"sqlite:///{db_path.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    get_settings.cache_clear()
    engine = None
    try:
        config = _alembic_config()
        script = ScriptDirectory.from_config(config)
        # A single linear head keeps upgrades deterministic.
        assert len(script.get_heads()) == 1
        assert script.get_bases() == [script.get_heads()[0]] or len(script.get_bases()) == 1

        command.upgrade(config, "head")

        engine = sa.create_engine(url)
        migrated_tables = set(sa.inspect(engine).get_table_names())
        assert "alembic_version" in migrated_tables
        ¶»§q«^