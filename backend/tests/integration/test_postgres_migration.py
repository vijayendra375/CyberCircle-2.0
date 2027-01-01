"""PostgreSQL-only migration regression; enabled in CI with a disposable service DB."""

from pathlib import Path
import os

from alembic import command
from alembic.config import Config
from concurrent.futures import ThreadPoolExecutor
import pytest
import sqlalchemy as sa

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
                ).scalar()
                if not exists:
                    connection.execute(sa.text(f'CREATE ROLE "{role}" NOLOGIN'))
        with engine.begin() as connection:
            connection.execute(
                sa.text(
                    """
                    INSERT INTO users
                        (id, email, display_name, role, preferred_language,
                         password_hash, is_active, created_at, updated_at)
                    VALUES
                        (1, 'legacy-postgres@example.test', 'Legacy User',
                         'student', 'en', 'not-a-real-password-hash', true,
                         now(), now())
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
        column = next(
            item for item in sa.inspect(engine).get_columns("users")
            if item["name"] == "is_verified"
        )
        assert column["default"] is None

        with engine.connect() as connection:
            public_tables = sa.inspect(connection).get_table_names(schema="public")
            public_sequences = connection.execute(
                sa.text(
                    "SELECT sequencename FROM pg_sequences WHERE schemaname = 'public'"
                )
            ).scalars().all()
            for role in ("anon", "authenticated"):
                for table_name in public_tables:
                    has_select = connection.execute(
                        sa.text(
                            "SELECT has_table_privilege(:role, :table_name, 'SELECT')"
                        ),
                        {"role": role, "table_name": f"public.{table_name}"},
                    ).scalar_one()
                    assert has_select is False, (role, table_name)
                for sequence_name in public_sequences:
                    has_usage = connection.execute(
                        sa.text(
                            "SELECT has_sequence_privilege(:role, :sequence_name, 'USAGE')"
                        ),
                        {"role": role, "sequence_name": f"public.{sequence_name}"},
                    ).scalar_one()
                    assert has_usage is False, (role, sequence_name)
            rls_tables = connection.execute(
                sa.text(
                    """
                    SELECT c.relname
                    FROM pg_class AS c
                    JOIN pg_namespace AS n ON n.oid = c.relnamespace
                    WHERE n.nspname = 'public' AND c.relkind = 'r'
                      AND c.relrowsecurity = false
                    """
                )
            ).scalars().all()
            assert rls_tables == []

            # Every public table has an explicit deny-all policy for both
            # browser roles. Verify that the policy still denies reads even
            # when a temporary grant is introduced inside a rolled-back test
            # transaction (the production migration also revokes the grant).
            policy_rows = connection.execute(
                sa.text(
                    "SELECT count(*) FROM pg_policies WHERE schemaname = 'public' "
                    "AND policyname IN ('deny_anon_direct_access', "
                    "'deny_authenticated_direct_access')"
                )
            ).scalar_one()
            assert policy_rows == len(public_tables) * 2

            backend_role = connection.execute(
                sa.text(
                    "SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole, "
                    "rolreplication, rolbypassrls FROM pg_roles "
                    "WHERE rolname = 'cybercircle_app'"
                )
            ).one()
            assert tuple(backend_role) == (False, False, False, False, False, False)
            assert connection.execute(
                sa.text(
                    "SELECT count(*) FROM pg_policies WHERE schemaname = 'public' "
                    "AND policyname = 'allow_backend_service'"
                )
            ).scalar_one() == len(public_tables)
            for table_name in public_tables:
                quoted_table = table_name.replace('"', '""')
                assert connection.execute(
                    sa.text(
                        "SELECT has_table_privilege('cybercircle_app', "
                        ":table_name, 'SELECT,INSERT,UPDATE,DELETE')"
                    ),
                    {"table_name": f"public.{quoted_table}"},
                ).scalar_one() is True, table_name
            for sequence_name in public_sequences:
                quoted_sequence = sequence_name.replace('"', '""')
                assert connection.execute(
                    sa.text(
                        "SELECT has_sequence_privilege('cybercircle_app', "
                        ":sequence_name, 'USAGE,SELECT,UPDATE')"
                    ),
                    {"sequence_name": f"public.{quoted_sequence}"},
                ).scalar_one() is True, sequence_name
            # The application group must not have schema ownership/DDL rights.
            assert connection.execute(
                sa.text("SELECT has_schema_privilege('cybercircle_app', 'public', 'CREATE')")
            ).scalar_one() is False

        with engine.begin() as connection:
            # Simulate PostgREST grants for both browser-facing roles. RLS must
            # still return no rows from every public application table.
            connection.execute(sa.text("GRANT USAGE ON SCHEMA public TO anon, authenticated"))
            connection.execute(sa.text("GRANT SELECT ON ALL TABLES IN SCHEMA public TO anon, authenticated"))
            for role in ("anon", "authenticated"):
                connection.execute(sa.text(f'SET LOCAL ROLE "{role}"'))
                for table_name in public_tables:
                    quoted_table = table_name.replace('"', '""')
                    visible_rows = connection.execute(
                        sa.text(f'SELECT count(*) FROM public."{quoted_table}"')
                    ).scalar_one()
                    assert visible_rows == 0, (role, table_name)
                connection.execute(sa.text("RESET ROLE"))

        # The login role is intentionally created without a password. The
        # operator supplies it privately; it inherits only the NOLOGIN group.
        with engine.connect() as connection:
            runtime_role = connection.execute(
                sa.text(
                    "SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole, "
                    "rolreplication, rolbypassrls FROM pg_roles "
                    "WHERE rolname = 'cybercircle_runtime'"
                )
            ).one()
            assert tuple(runtime_role) == (True, False, False, False, False, False)
            assert connection.execute(
                sa.text("SELECT pg_has_role('cybercircle_runtime', 'cybercircle_app', 'MEMBER')")
            ).scalar_one() is True

        # The runtime login inherits the narrow group role's table privileges
        # and RLS policy; it does not own tables or bypass row security.
        with engine.begin() as connection:
            connection.execute(sa.text('SET LOCAL ROLE "cybercircle_runtime"'))
            visible_users = connection.execute(
                sa.text("SELECT id FROM public.users WHERE id = 1")
            ).scalars().all()
            assert visible_users == [1]

        # The same database key must be serialized across independent
        # connections: exactly the configured number of concurrent requests
        # are admitted, not one limit per worker/process.
        from sqlalchemy.orm import Session

        def attempt() -> bool:
            with Session(engine) as session:
                allowed, _ = persistent_hit(session, "postgres-concurrency-test", 10)
                session.commit()
                return allowed

        with ThreadPoolExecutor(max_workers=16) as executor:
            admitted = list(executor.map(lambda _: attempt(), range(32)))
        assert sum(admitted) == 10
    finally:
        if engine is not None:
            engine.dispose()
        get_settings.cache_clear()
