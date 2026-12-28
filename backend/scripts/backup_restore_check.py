#!/usr/bin/env python3
"""Create an encrypted PostgreSQL logical backup and verify restore to an EMPTY isolated DB.

Required environment:
  SOURCE_DATABASE_URL       source Supabase/PostgreSQL URL (never printed)
  RESTORE_DATABASE_URL      isolated restore target on a DIFFERENT host/project
  BACKUP_PASSPHRASE         strong passphrase used by GPG
Optional:
  BACKUP_OUTPUT             encrypted output path (default: ./cybercircle-<UTC>.dump.gpg)

This script never drops tables or overwrites a non-empty restore target.
It requires pg_dump, pg_restore, psql and gpg on PATH.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import unquote, urlsplit

import psycopg2
from psycopg2 import sql as psycopg_sql


def parse_database_url(value: str, name: str) -> dict[str, str]:
    parsed = urlsplit(value.replace("postgresql+psycopg2://", "postgresql://", 1))
    if parsed.scheme not in {"postgres", "postgresql"} or not parsed.hostname:
        raise SystemExit(f"{name} must be a PostgreSQL URL.")
    database = unquote(parsed.path.lstrip("/"))
    username = unquote(parsed.username or "")
    password = unquote(parsed.password or "")
    if not database or not username or not password:
        raise SystemExit(f"{name} must include database, username and password.")
    return {
        "host": parsed.hostname,
        "port": str(parsed.port or 5432),
        "database": database,
        "username": username,
        "password": password,
    }


def pgpass_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace(":", "\\:")


def sslmode_for(db: dict[str, str]) -> str:
    """Require TLS for remote PostgreSQL; allow plaintext only on loopback CI services."""
    if db["host"].casefold() in {"localhost", "127.0.0.1", "::1"}:
        return "disable"
    return "require"


def run(command: list[str], env: dict[str, str], *, input_bytes: bytes | None = None) -> str:
    try:
        result = subprocess.run(
            command, env=env, input=input_bytes, capture_output=True, check=True,
        )
    except subprocess.CalledProcessError as exc:
        # Do not print command arguments or environment: they contain database endpoints.
        detail = exc.stderr.decode("utf-8", "replace")[-1200:]
        raise SystemExit(f"Backup/restore command failed (exit {exc.returncode}). {detail}") from None
    return result.stdout.decode("utf-8", "replace").strip()


def psql_query(db: dict[str, str], env: dict[str, str], query: str) -> str:
    connection_env = env.copy()
    connection_env["PGSSLMODE"] = sslmode_for(db)
    return run([
        "psql", "--no-psqlrc", "--tuples-only", "--no-align",
        "--host", db["host"], "--port", db["port"],
        "--username", db["username"], "--dbname", db["database"],
        "--command", query,
    ], connection_env)


def public_snapshot(db: dict[str, str], env: dict[str, str]) -> tuple[dict[str, int], str | None]:
    """Capture public base-table row counts and Alembic revision without reading row contents."""
    names = psql_query(
        db, env,
        "SELECT tablename FROM pg_catalog.pg_tables "
        "WHERE schemaname = 'public' ORDER BY tablename",
    )
    counts: dict[str, int] = {}
    for table_name in names.splitlines():
        # Names originate in PostgreSQL metadata; quote as identifiers defensively.
        identifier = table_name.replace('"', '""')
        counts[table_name] = int(
            psql_query(db, env, f'SELECT count(*) FROM public."{identifier}"')
        )
    revision = None
    if "alembic_version" in counts:
        revision = psql_query(
            db, env, "SELECT version_num FROM public.alembic_version ORDER BY version_num"
        )
    return counts, revision


def exported_source_snapshot(db: dict[str, str]):
    """Hold a repeatable-read snapshot for both pg_dump and source row counts."""
    connection = psycopg2.connect(
        host=db["host"],
        port=db["port"],
        dbname=db["database"],
        user=db["username"],
        password=db["password"],
        sslmode=sslmode_for(db),
        connect_timeout=15,
    )
    connection.set_session(
        isolation_level="REPEATABLE READ",
        readonly=True,
        autocommit=False,
    )
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_export_snapshot()")
            snapshot_id = cursor.fetchone()[0]
            cursor.execute(
                "SELECT tablename FROM pg_catalog.pg_tables "
                "WHERE schemaname = 'public' ORDER BY tablename"
            )
            table_names = [row[0] for row in cursor.fetchall()]
            counts: dict[str, int] = {}
            for table_name in table_names:
                cursor.execute(
                    psycopg_sql.SQL("SELECT count(*) FROM {}.{}").format(
                        psycopg_sql.Identifier("public"),
                        psycopg_sql.Identifier(table_name),
                    )
                )
                counts[table_name] = int(cursor.fetchone()[0])
            revision = None
            if "alembic_version" in counts:
                cursor.execute(
                    "SELECT version_num FROM public.alembic_version ORDER BY version_num"
                )
                revision = "\n".join(row[0] for row in cursor.fetchall())
        return connection, snapshot_id, counts, revision
    except Exception:
        connection.rollback()
        connection.close()
        raise


def main() -> int:
    for executable in ("pg_dump", "pg_restore", "psql", "gpg"):
        if shutil.which(executable) is None:
            raise SystemExit(f"Required executable not found: {executable}")

    source_url = os.environ.get("SOURCE_DATABASE_URL", "")
    restore_url = os.environ.get("RESTORE_DATABASE_URL", "")
    passphrase = os.environ.get("BACKUP_PASSPHRASE", "")
    if not source_url or not restore_url or len(passphrase) < 20:
        raise SystemExit(
            "Set SOURCE_DATABASE_URL, RESTORE_DATABASE_URL and a BACKUP_PASSPHRASE "
            "of at least 20 characters."
        )

    source = parse_database_url(source_url, "SOURCE_DATABASE_URL")
    target = parse_database_url(restore_url, "RESTORE_DATABASE_URL")
    source_endpoint = (
        source["host"].casefold(), source["port"], source["database"]
    )
    target_endpoint = (
        target["host"].casefold(), target["port"], target["database"]
    )
    if source_endpoint == target_endpoint:
        raise SystemExit(
            "Restore target must be a different PostgreSQL database endpoint."
        )

    output = Path(os.environ.get(
        "BACKUP_OUTPUT",
        f"cybercircle-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}.dump.gpg",
    )).expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        raise SystemExit("BACKUP_OUTPUT already exists; choose a new path to avoid overwriting.")

    with tempfile.TemporaryDirectory(prefix="cybercircle-backup-") as temp_name:
        temp = Path(temp_name)
        passfile = temp / ".pgpass"
        passfile.write_text(
            "\n".join(
                ":".join(pgpass_escape(item) for item in (
                    db["host"], db["port"], db["database"], db["username"], db["password"]
                ))
                for db in (source, target)
            ) + "\n",
            encoding="utf-8",
        )
        passfile.chmod(0o600)
        env = os.environ.copy()
        env.update({"PGPASSFILE": str(passfile), "PGCONNECT_TIMEOUT": "15"})

        source_connection, snapshot_id, source_tables, source_revision = (
            exported_source_snapshot(source)
        )
        if not source_tables:
            source_connection.rollback()
            source_connection.close()
            raise SystemExit("Source public schema has no base tables; refusing an empty backup.")

        dump = temp / "cybercircle.dump"
        try:
            source_env = env.copy()
            source_env["PGSSLMODE"] = sslmode_for(source)
            run([
                "pg_dump", "--format=custom", "--schema=public", "--no-owner", "--no-acl",
                f"--snapshot={snapshot_id}",
                "--host", source["host"], "--port", source["port"],
                "--username", source["username"], "--dbname", source["database"],
                "--file", str(dump),
            ], source_env)
        finally:
            # The exported snapshot remains valid until its owning transaction
            # ends. Release it immediately after pg_dump has consumed it.
            source_connection.rollback()
            source_connection.close()

        # GPG authenticates the encrypted archive; plaintext exists only in the
        # private temporary directory and is removed when this process exits.
        run([
            "gpg", "--batch", "--yes", "--pinentry-mode", "loopback",
            "--passphrase-fd", "0", "--symmetric", "--cipher-algo", "AES256",
            "--output", str(output), str(dump),
        ], env, input_bytes=(passphrase + "\n").encode())

        empty_count = psql_query(
            target, env,
            "SELECT count(*) FROM pg_catalog.pg_tables WHERE schemaname = 'public'",
        )
        if empty_count != "0":
            output.unlink(missing_ok=True)
            raise SystemExit(
                "Restore target is not empty. No restore was attempted and the new "
                "encrypted backup was removed. Choose a dedicated empty restore database."
            )

        restored_dump = temp / "restored.dump"
        run([
            "gpg", "--batch", "--yes", "--pinentry-mode", "loopback",
            "--passphrase-fd", "0", "--output", str(restored_dump),
            "--decrypt", str(output),
        ], env, input_bytes=(passphrase + "\n").encode())

        target_env = env.copy()
        target_env["PGSSLMODE"] = sslmode_for(target)
        # PostgreSQL creates the public schema in every new database. A
        # pg_dump custom archive also contains a CREATE SCHEMA public entry,
        # so an otherwise empty target would fail with "schema public already
        # exists". The target has already been proven to contain no public
        # tables; remove only that empty default schema and recreate it under
        # the restore account before applying the archive.
        public_objects = psql_query(
            target, env,
            "SELECT count(*) FROM pg_catalog.pg_class c "
            "JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'public' AND c.relkind IN ('r','p','v','m','S','f')",
        )
        if public_objects != "0":
            output.unlink(missing_ok=True)
            raise SystemExit(
                "Restore target public schema contains database objects. "
                "No restore was attempted; choose a dedicated empty restore database."
            )
        # A newly created PostgreSQL database already contains an empty
        # public schema. The archive contains CREATE SCHEMA public, so remove
        # only the schema proven empty above; pg_restore then recreates it.
        # This is safe only for the dedicated restore target checked earlier.
        psql_query(target, env, 'DROP SCHEMA public')

        # PostgreSQL roles are cluster-scoped and are not included in pg_dump.
        # Recreate the non-login Supabase browser roles referenced by restored
        # RLS policies, with no privileges in this isolated restore cluster.
        # Also provision the application's NOLOGIN group role before restoring
        # its policy definitions. Never create a login or grant table access.
        psql_query(
            target, env,
            "DO $restore$ BEGIN "
            "IF NOT EXISTS (SELECT 1 FROM pg_catalog.pg_roles "
            "WHERE rolname = 'anon') THEN "
            "EXECUTE 'CREATE ROLE anon NOLOGIN NOSUPERUSER NOCREATEDB "
            "NOCREATEROLE NOREPLICATION NOBYPASSRLS'; "
            "END IF; "
            "IF NOT EXISTS (SELECT 1 FROM pg_catalog.pg_roles "
            "WHERE rolname = 'authenticated') THEN "
            "EXECUTE 'CREATE ROLE authenticated NOLOGIN NOSUPERUSER NOCREATEDB "
            "NOCREATEROLE NOREPLICATION NOBYPASSRLS'; "
            "END IF; "
            "IF NOT EXISTS (SELECT 1 FROM pg_catalog.pg_roles "
            "WHERE rolname = 'cybercircle_app') THEN "
            "EXECUTE 'CREATE ROLE cybercircle_app NOLOGIN NOSUPERUSER "
            "NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS'; "
            "END IF; END $restore$",
        )
        role_flags = psql_query(
            target, env,
            "SELECT rolcanlogin::int || ',' || rolsuper::int || ',' || "
            "rolcreatedb::int || ',' || rolcreaterole::int || ',' || "
            "rolreplication::int || ',' || rolbypassrls::int "
            "FROM pg_catalog.pg_roles WHERE rolname = 'cybercircle_app'",
        )
        if role_flags != "0,0,0,0,0,0":
            output.unlink(missing_ok=True)
            raise SystemExit(
                "Restore target cybercircle_app role exists with unsafe privileges; "
                "refusing to restore policies."
            )

        run([
            "pg_restore", "--exit-on-error", "--single-transaction",
            "--no-owner", "--no-acl",
            "--host", target["host"], "--port", target["port"],
            "--username", target["username"], "--dbname", target["database"],
            str(restored_dump),
        ], target_env)

        restored_tables, restored_revision = public_snapshot(target, env)
        if set(restored_tables) != set(source_tables):
            raise SystemExit(
                "Restore verification failed: source and restored public table sets differ. "
                "The encrypted backup was retained for investigation."
            )
        # Compare every table's row count, not only aggregate totals: equal
        # totals can conceal a missing row in one table and an extra row in another.
        count_mismatches = {
            name: {"source": source_tables[name], "restored": restored_tables.get(name)}
            for name in source_tables
            if restored_tables.get(name) != source_tables[name]
        }
        if count_mismatches:
            mismatch_names = ", ".join(sorted(count_mismatches))
            raise SystemExit(
                "Restore verification failed: per-table row counts differ for "
                f"{mismatch_names}. The encrypted backup was retained for investigation."
            )
        if restored_revision != source_revision:
            raise SystemExit(
                "Restore verification failed: source and restored Alembic revisions differ. "
                "The encrypted backup was retained for investigation."
            )
        if "users" not in restored_tables:
            raise SystemExit(
                "Restore verification failed: public.users is missing. "
                "The encrypted backup was retained for investigation."
            )

        digest = hashlib.sha256()
        with output.open("rb") as archive:
            for chunk in iter(lambda: archive.read(1024 * 1024), b""):
                digest.update(chunk)
        total_rows = sum(restored_tables.values())
        print(f"Encrypted backup created: {output}")
        print(f"SHA-256: {digest.hexdigest()}")
        print(f"Restore verified on separate host: {target['host']}")
        print(
            f"Restored public tables: {len(restored_tables)}; "
            f"restored public rows: {total_rows}; restored users: {restored_tables['users']}"
        )
        print(f"Restored Alembic revision: {restored_revision or 'not present'}")
        print(
            "Source and restored table sets, per-table row counts, and Alembic "
            "revision matched against the same exported PostgreSQL snapshot."
        )
        print("Keep the passphrase separately from the backup file.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
