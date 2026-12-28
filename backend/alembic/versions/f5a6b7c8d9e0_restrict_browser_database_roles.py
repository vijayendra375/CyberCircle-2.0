"""Restrict browser-facing Supabase roles from application tables.

Revision ID: f5a6b7c8d9e0
Revises: e4f5a6b7c8d9
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f5a6b7c8d9e0"
down_revision: str | None = "e4f5a6b7c8d9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_BROWSER_ROLES = ("anon", "authenticated")
_BACKEND_ROLE = "cybercircle_app"


def upgrade() -> None:
    connection = op.get_bind()
    # RLS, PostgreSQL roles and grants are PostgreSQL-specific. SQLite is used
    # for fast unit/migration-shape tests and must not attempt catalog queries.
    if connection.dialect.name != "postgresql":
        return

    # Supabase exposes public-schema objects through PostgREST. This app uses
    # its FastAPI backend for all data access, so browser roles must not have
    # direct SQL privileges on application tables or sequences. Check role
    # existence so the migration also runs unchanged on vanilla PostgreSQL CI.
    for role in _BROWSER_ROLES:
        exists = connection.execute(
            sa.text("SELECT 1 FROM pg_roles WHERE rolname = :role"),
            {"role": role},
        ).scalar()
        if not exists:
            continue

        quoted_role = '"' + role.replace('"', '""') + '"'
        op.execute(
            f"REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM {quoted_role}"
        )
        op.execute(
            f"REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM {quoted_role}"
        )
        # Apply the same restriction to future tables created by the role
        # running this migration (the normal Supabase migration owner).
        op.execute(
            f"ALTER DEFAULT PRIVILEGES IN SCHEMA public "
            f"REVOKE ALL ON TABLES FROM {quoted_role}"
        )
        op.execute(
            f"ALTER DEFAULT PRIVILEGES IN SCHEMA public "
            f"REVOKE ALL ON SEQUENCES FROM {quoted_role}"
        )

    # A NOLOGIN group role receives only application DML privileges. A separate
    # login role must be provisioned out-of-band and granted membership after
    # its credential is stored in the deployment secret manager. Never put a
    # password in a migration or repository.
    backend_role = connection.execute(
        sa.text("SELECT 1 FROM pg_roles WHERE rolname = :role"),
        {"role": _BACKEND_ROLE},
    ).scalar()
    if not backend_role:
        op.execute(
            "CREATE ROLE cybercircle_app NOLOGIN NOSUPERUSER NOCREATEDB "
            "NOCREATEROLE NOREPLICATION NOBYPASSRLS"
        )
    else:
        op.execute(
            "ALTER ROLE cybercircle_app NOLOGIN NOSUPERUSER NOCREATEDB "
            "NOCREATEROLE NOREPLICATION NOBYPASSRLS"
        )

    # The runtime login is separate from the migration owner. It is created
    # without a password; the operator sets its credential privately in
    # Supabase and configures DATABASE_URL in the deployment secret manager.
    runtime_role = "cybercircle_runtime"
    runtime_exists = connection.execute(
        sa.text("SELECT 1 FROM pg_roles WHERE rolname = :role"),
        {"role": runtime_role},
    ).scalar()
    if not runtime_exists:
        op.execute(
            "CREATE ROLE cybercircle_runtime LOGIN INHERIT NOSUPERUSER NOCREATEDB "
            "NOCREATEROLE NOREPLICATION NOBYPASSRLS"
        )
    else:
        op.execute(
            "ALTER ROLE cybercircle_runtime LOGIN INHERIT NOSUPERUSER NOCREATEDB "
            "NOCREATEROLE NOREPLICATION NOBYPASSRLS"
        )
    op.execute("GRANT cybercircle_app TO cybercircle_runtime")

    preparer = connection.dialect.identifier_preparer
    quoted_backend_role = preparer.quote(_BACKEND_ROLE)
    op.execute("GRANT USAGE ON SCHEMA public TO cybercircle_app")
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public "
        "TO cybercircle_app"
    )
    op.execute(
        "GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public "
        "TO cybercircle_app"
    )
    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, "
        "UPDATE, DELETE ON TABLES TO cybercircle_app"
    )
    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT, "
        "UPDATE ON SEQUENCES TO cybercircle_app"
    )

    # The trusted FastAPI role receives CRUD through RLS. Per-user ownership
    # remains enforced by FastAPI authorization; auth.uid() is not suitable
    # because this application uses its own session model, not Supabase Auth.
    for table_name in sa.inspect(connection).get_table_names(schema="public"):
        quoted_table = preparer.quote(table_name)
        op.execute(f"ALTER TABLE public.{quoted_table} ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {preparer.quote('allow_backend_service')} "
            f"ON public.{quoted_table} FOR ALL TO {quoted_backend_role} "
            "USING (true) WITH CHECK (true)"
        )
        for role in _BROWSER_ROLES:
            exists = connection.execute(
                sa.text("SELECT 1 FROM pg_roles WHERE rolname = :role"),
                {"role": role},
            ).scalar()
            if not exists:
                continue
            policy_name = f"deny_{role}_direct_access"
            quoted_policy = preparer.quote(policy_name)
            quoted_role = preparer.quote(role)
            op.execute(
                f"CREATE POLICY {quoted_policy} ON public.{quoted_table} "
                f"FOR ALL TO {quoted_role} USING (false) WITH CHECK (false)"
            )


def downgrade() -> None:
    # Deliberately do not restore broad browser-role grants or disable RLS.
    # A schema rollback must not silently weaken database access controls.
    pass
