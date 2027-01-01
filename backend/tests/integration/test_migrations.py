"""Tests: Alembic migrations build the same schema as the SQLAlchemy models."""

from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
import sqlalchemy as sa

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
        model_tables = set(Base.metadata.tables)
        assert migrated_tables - {"alembic_version"} == model_tables

        with engine.connect() as connection:
            context = MigrationContext.configure(
                connection, opts={"compare_type": True, "compare_server_default": True}
            )
            diffs = compare_metadata(context, Base.metadata)
        assert diffs == [], f"model/migration drift detected: {diffs}"

        # The applied revision equals the script head.
        with engine.connect() as connection:
            current = MigrationContext.configure(connection).get_current_revision()
        assert current == script.get_current_head()
    finally:
        if engine is not None:
            engine.dispose()
        get_settings.cache_clear()


def test_upgrade_from_previous_revision_preserves_existing_rows(
    tmp_path, monkeypatch
):
    """Regression: upgrading a populated DB at d172a79bf6a0 to head must add
    ai_explanation_text WITHOUT touching existing risk_assessments rows."""
    db_path = tmp_path / "populated.db"
    url = f"sqlite:///{db_path.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    get_settings.cache_clear()
    config = _alembic_config()
    try:
        # Build the schema as of the PREVIOUS revision, then seed a row.
        command.upgrade(config, "d172a79bf6a0")
        engine = sa.create_engine(url)
        with engine.begin() as connection:
            connection.execute(
                sa.text(
                    """
                    INSERT INTO risk_assessments
                        (scan_id, risk_score, risk_level, confidence,
                         explanation_text, explanation_source, ai_status,
                         scoring_version, created_at)
                    VALUES
                        (1, 42, 'medium', 0.5, 'legacy explanation',
                         'deterministic', 'not_requested', '1.0',
                         '2026-01-01 00:00:00.000000+00:00')
                    """
                )
            )
        engine.dispose()

        # Upgrade to head: the column appears, the legacy row survives.
        command.upgrade(config, "head")
        engine = sa.create_engine(url)
        columns = {
            column["name"]
            for column in sa.inspect(engine).get_columns("risk_assessments")
        }
        assert "ai_explanation_text" in columns
        with engine.connect() as connection:
            row = connection.execute(
                sa.text(
                    "SELECT risk_score, risk_level, explanation_text, "
                    "ai_explanation_text FROM risk_assessments"
                )
            ).one()
        assert tuple(row) == (42, "medium", "legacy explanation", None)
        engine.dispose()
    finally:
        get_settings.cache_clear()


def test_initial_migration_is_reversible_and_reappliable(tmp_path, monkeypatch):
    db_path = tmp_path / "roundtrip.db"
    url = f"sqlite:///{db_path.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    get_settings.cache_clear()
    engine = None
    try:
        config = _alembic_config()
        command.upgrade(config, "head")

        engine = sa.create_engine(url)
        assert set(Base.metadata.tables) <= set(sa.inspect(engine).get_table_names())

        command.downgrade(config, "base")
        remaining = set(sa.inspect(engine).get_table_names())
        assert remaining <= {"alembic_version"}
        assert not (remaining & set(Base.metadata.tables))

        command.upgrade(config, "head")
        assert set(Base.metadata.tables) <= set(sa.inspect(engine).get_table_names())
    finally:
        if engine is not None:
            engine.dispose()
        get_settings.cache_clear()


def test_email_verification_migration_backfills_existing_users(tmp_path, monkeypatch):
    """Existing PostgreSQL/SQLite rows receive a valid unverified state."""
    db_path = tmp_path / "existing-users.db"
    url = f"sqlite:///{db_path.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    get_settings.cache_clear()
    engine = None
    try:
        config = _alembic_config()
        # Stop immediately before the email-verification migration.
        command.upgrade(config, "a1b2c3d4e5f6")
        engine = sa.create_engine(url)
        with engine.begin() as connection:
            connection.execute(
                sa.text(
                    """
                    INSERT INTO users
                        (id, email, display_name, role, preferred_language,
                         password_hash, is_active, created_at, updated_at)
                    VALUES
                        (1, 'legacy@example.test', 'Legacy User', 'student', 'en',
                         'not-a-real-password-hash', 1,
                         '2026-01-01 00:00:00.000000+00:00',
                         '2026-01-01 00:00:00.000000+00:00')
                    """
                )
            )
        engine.dispose()
        engine = None

        command.upgrade(config, "head")
        engine = sa.create_engine(url)
        with engine.connect() as connection:
            row = connection.execute(
                sa.text(
                    "SELECT is_verified, verification_token_hash, "
                    "verification_token_expires_at FROM users WHERE id = 1"
                )
            ).one()
        assert tuple(row) == (False, None, None)

        is_verified_column = next(
            column for column in sa.inspect(engine).get_columns("users")
            if column["name"] == "is_verified"
        )
        assert is_verified_column["default"] is None
    finally:
        if engine is not None:
            engine.dispose()
        get_settings.cache_clear()
