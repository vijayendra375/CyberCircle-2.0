"""Activity timeline service with keyset pagination (feature 4)."""

import base64
import binascii
from datetime import datetime

from sqlalchemy import select, tuple_
from sqlalchemy.orm import Session

from app.core.errors import ValidationFailed
from app.core.time import as_aware
from app.models.scan import Scan
from app.models.user import User
from app.schemas.activity import ActivityItem, ActivityPage
from app.services.excerpts import scan_excerpt


def encode_cursor(created_at: datetime, scan_id: int) -> str:
    payload = f"{as_aware(created_at).isoformat()}|{scan_id}"
    return base64.urlsafe_b64encode(payload.encode("utf-8")).decode("ascii")


def decode_cursor(cursor: str) -> tuple[datetime, int]:
    try:
        payload = base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8")
        timestamp_raw, id_raw = payload.rsplit("|", 1)
        return datetime.fromisoformat(timestamp_raw), int(id_raw)
    except (ValueError, binascii.Error, UnicodeDecodeError) as exc:
        raise ValidationFailed(
            "Invalid pagination cursor.",
            details=[{"field": "cursor", "issue": "The cursor is malformed."}],
        ) from exc


def list_activity(
    db: Session, user: User, *, cursor: str | None, limit: int
) -> ActivityPage:
    limit = max(1, min(limit, 100))
    stmt = (
        select(Scan)
        .where(Scan.user_id == user.id)
        .order_by(Scan.created_at.desc(), Scan.id.desc())
        .limit(limit + 1)
    )
    if cursor:
        created_at, scan_id = decode_cursor(cursor)
        stmt = stmt.where(tuple_(Scan.created_at, Scan.id) < tuple_(created_at, scan_id))

    rows = db.scalars(stmt).all()
    has_more = len(rows) > limit
    rows = rows[:limit]

    items = []
    for scan in rows:
        assessment = scan.assessment
        items.append(
            ActivityItem(
                id=scan.id,
                kind=scan.kind,
                status=scan.status,
                risk_level=assessment.risk_level if assessment else None,
                risk_score=assessment.risk_score if assessment else None,
                confidence=assessment.confidence if assessment else None,
                ai_status=assessment.ai_status if assessment else None,
                excerpt=scan_excerpt(scan),
                created_at=scan.created_at,
            )
        )

    next_cursor = None
    if has_more and rows:
        last = rows[-1]
        next_cursor = encode_cursor(last.created_at, last.id)
    return ActivityPage(items=items, next_cursor=next_cursor)
