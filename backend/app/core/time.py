"""Time helpers. All timestamps are stored and compared as UTC.

SQLite returns naive datetimes, so Python-side comparisons go through
``as_aware`` to avoid aware/naive comparison errors.
"""

from datetime import UTC, datetime


def utcnow() -> datetime:
    return datetime.now(UTC)


def as_aware(value: datetime) -> datetime:
    """Treat naive datetimes (as returned by SQLite) as UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value
