"""Retention cleanup: delete scans older than each user's retention preference.

Run manually in this demonstration (no background scheduler):

    .\\.venv\\Scripts\\python.exe -m app.db.cleanup
"""

from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.time import utcnow
from app.db.base import Database
from app.models.scan import Scan
from app.models.user import User


def cleanup_expired_scans(db: Session) -> dict[str, int]:
    now = utcnow()
    deleted = 0
    for user in db.scalars(select(User)).all():
        months = user.privacy.retention_months if user.privacy else 12
        cutoff = now - timedelta(days=30 * months)
        result = db.execute(
            delete(Scan).where(Scan.user_id == user.id, Scan.created_at < cutoff)
        )
        deleted += result.rowcount or 0
    db.commit()
    return {"deleted_scans": deleted}


def main() -> None:
    settings = get_settings()
    database = Database(settings.database_url)
    try:
        with database.session() as session:
            result = cleanup_expired_scans(session)
    finally:
        database.dispose()
    print(
        f"Deleted {result['deleted_scans']} scan(s) older than the configured retention."
    )


if __name__ == "__main__":
    main()
