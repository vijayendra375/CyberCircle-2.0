"""Maintenance: purge expired sessions and retention-expired scans (H3).

Run by the maintainer (no scheduler exists in this demonstration — say so
honestly in any docs that mention retention):

    .venv\\Scripts\\python.exe -m app.maintenance.purge

Expired sessions are ALSO purged opportunistically on every successful
login (one bounded DELETE), so stale sessions cannot accumulate while the
app is in use. Retention-based scan deletion happens only when this command
is invoked.

A "month" of retention is approximated as 30 days (documented limitation).
"""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.time import utcnow
from app.db.base import Database
from app.models.scan import Scan
from app.models.user import PrivacySettings, User, UserSession

DAYS_PER_RETENTION_MONTH = 30


def purge_expired_sessions(db: Session) -> int:
    """Delete sessions whose expires_at is in the past. Returns the count."""
    now = utcnow()
    result = db.execute(delete(UserSession).where(UserSession.expires_at <= now))
    return int(result.rowcount or 0)


def purge_retention_expired_scans(db: Session) -> int:
    """Delete scans older than each user's retention_months setting.

    Returns the total number of deleted scans (child rows cascade).
    """
    rows = db.execute(
        select(User.id, PrivacySettings.retention_months)
        .join(PrivacySettings, PrivacySettings.user_id == User.id)
    ).all()
    now = utcnow()
    total = 0
    for user_id, retention_months in rows:
        cutoff = now - timedelta(days=DAYS_PER_RETENTION_MONTH * retention_months)
        result = db.execute(
            delete(Scan).where(Scan.user_id == user_id, Scan.created_at <= cutoff)
        )
        total += int(result.rowcount or 0)
    return total


def run_purge(db: Session) -> dict[str, int]:
    """Run all purge tasks in one transaction. Returns counts."""
    sessions = purge_expired_sessions(db)
    scans = purge_retention_expired_scans(db)
    db.commit()
    return {"expired_sessions_deleted": sessions, "retention_scans_deleted": scans}


def main() -> None:
    settings = get_settings()
    database = Database(settings.database_url)
    try:
        with database.session() as session:
            counts = run_purge(session)
    finally:
        database.dispose()
    print(
        "purge complete: "
        f"expired_sessions_deleted={counts['expired_sessions_deleted']} "
        f"retention_scans_deleted={counts['retention_scans_deleted']}"
    )


if __name__ == "__main__":
    main()