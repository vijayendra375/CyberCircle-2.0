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


def upgrade() -> None:
    connection = op.get_bind()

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

    # Enable RLS on every application table in public. Browser roles have
    # no table grants, and the FastAPI service remains the sole data path.
    # The migration owner can still perform schema/data migrations; the
    # separately configured runtime role must be non-owner and least-privilege.
    preparer = connection.dialect.identifier_preparer
    for table_name in sa.inspect(connection).get_table_names(schema="public"):
        quoted_table = preparer.quote(table_name)
        op.execute(f"ALTER TABLE public.{quoted_table} ENABLE ROW LEVEL SECURITY")
        # Keep browser roles explicitly denied even if a later change
        # accidentally reintroduces table grants. The application uses its
        # FastAPI session model, not Supabase Auth JWTs, so auth.uid()-based
        # ownership policies would be incorrect here. Backend access is
        # deliberately separate from browser-facing PostgREST access.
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
