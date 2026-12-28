"""Safe deployment preflight: report configuration presence, never secret values."""
from __future__ import annotations

import argparse
import os
from collections.abc import Mapping
from urllib.parse import urlsplit


def inspect_environment(
    env: Mapping[str, str], *, frontend: bool = False, release: bool = False
) -> tuple[list[tuple[str, bool, bool]], bool]:
    checks: list[tuple[str, bool, bool]] = []

    def add(name: str, required: bool, valid: bool, note: str = "") -> None:
        checks.append((name, required, valid))

    if frontend:
        proxy = env.get("NEXT_PUBLIC_API_PROXY", "").strip().lower()
        add("NEXT_PUBLIC_API_PROXY", True, proxy == "true")
        api_base = env.get("NEXT_PUBLIC_API_BASE_URL", "").strip()
        try:
            parsed = urlsplit(api_base)
            api_valid = parsed.scheme == "https" and bool(parsed.netloc)
        except ValueError:
            api_valid = False
        add("NEXT_PUBLIC_API_BASE_URL", True, api_valid)
    else:
        add("ENVIRONMENT", True, env.get("ENVIRONMENT", "").strip().lower() == "production" or env.get("VERCEL_ENV", "").strip().lower() == "production")
        database_url = env.get("DATABASE_URL", "").strip()
        try:
            parsed_db = urlsplit(database_url)
            db_valid = (
                parsed_db.scheme.startswith("postgresql")
                and bool(parsed_db.hostname)
                and bool(parsed_db.path.strip("/"))
            )
        except ValueError:
            db_valid = False
        add("DATABASE_URL", True, db_valid)
        secret = env.get("SECRET_KEY", "").strip()
        add("SECRET_KEY", True, len(secret) >= 32)
        origins = [part.strip() for part in env.get("CORS_ORIGINS", "").split(",") if part.strip()]
        cors_valid = bool(origins)
        for origin in origins:
            try:
                parsed_origin = urlsplit(origin)
                cors_valid = cors_valid and parsed_origin.scheme == "https" and bool(parsed_origin.netloc) and parsed_origin.path in ("", "/") and not parsed_origin.query and not parsed_origin.fragment and not parsed_origin.username and not parsed_origin.password
            except ValueError:
                cors_valid = False
        add("CORS_ORIGINS", True, cors_valid)
        add("GROQ_API_KEY", False, bool(env.get("GROQ_API_KEY", "").strip()))
        add("GROQ_MODEL", False, bool(env.get("GROQ_MODEL", "").strip()))
        if release:
            for name in ("SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "SMTP_FROM"):
                add(name, True, bool(env.get(name, "").strip()))
            try:
                smtp_port_valid = 1 <= int(env.get("SMTP_PORT", "")) <= 65535
            except (TypeError, ValueError):
                smtp_port_valid = False
            add("SMTP_PORT_RANGE", True, smtp_port_valid)
            add("SMTP_USE_TLS", True, env.get("SMTP_USE_TLS", "true").strip().lower() in {"true", "1", "yes"})

    failed = any(required and not valid for _, required, valid in checks)
    return checks, failed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frontend", action="store_true", help="check frontend deployment variables")
    parser.add_argument("--release", action="store_true", help="also require SMTP for real account email flows")
    args = parser.parse_args()
    checks, failed = inspect_environment(os.environ, frontend=args.frontend, release=args.release)
    print("CyberCircle configuration preflight (values are never displayed)")
    for name, required, valid in checks:
        status = "SET/VALID" if valid else ("MISSING/INVALID" if required else "OPTIONAL — not set")
        print(f"{name}: {status}")
    print("PREFLIGHT: FAIL" if failed else "PREFLIGHT: PASS")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
