"""Global search service (feature 5).

Queries are ORM-parameterized; LIKE wildcards in the user's query are escaped.
English-only product (D-024): lesson results are restricted to the English
library; historical Hindi lesson rows remain in the database but are not
surfaced.
"""

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.errors import ValidationFailed
from app.core.time import utcnow
from app.models.community import CommunityAlert
from app.models.enums import Language
from app.models.learning import Lesson
from app.models.scan import MessageScan, Scan, UrlScan
from app.models.user import User
from app.schemas.search import AlertHit, LessonHit, ScanHit, SearchResponse
from app.services.excerpts import scan_excerpt

MIN_QUERY_LENGTH = 2
MAX_QUERY_LENGTH = 100
_RESULT_LIMIT = 20


def escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def search(
    db: Session,
    user: User,
    *,
    query: str,
    result_type: str = "all",
) -> SearchResponse:
    normalized = " ".join(query.split())
    if len(normalized) < MIN_QUERY_LENGTH:
        raise ValidationFailed(
            f"Search needs at least {MIN_QUERY_LENGTH} characters.",
            details=[{"field": "q", "issue": "Query is too short."}],
        )
    if len(normalized) > MAX_QUERY_LENGTH:
        raise ValidationFailed(
            f"Search is limited to {MAX_QUERY_LENGTH} characters.",
            details=[{"field": "q", "issue": "Query is too long."}],
        )

    pattern = f"%{escape_like(normalized)}%"
    lessons: list[LessonHit] = []
    scans: list[ScanHit] = []
    alerts: list[AlertHit] = []

    if result_type in ("all", "lessons"):
        rows = db.scalars(
            select(Lesson)
            .where(
                Lesson.language == Language.en,
                or_(
                    Lesson.title.ilike(pattern, escape="\\"),
                    Lesson.content.ilike(pattern, escape="\\"),
                ),
            )
            .order_by(Lesson.difficulty, Lesson.title)
            .limit(_RESULT_LIMIT)
        ).all()
        lessons = [
            LessonHit(
                slug=lesson.slug,
                title=lesson.title,
                module=lesson.module,
                language=lesson.language,
                difficulty=lesson.difficulty,
            )
            for lesson in rows
        ]

    if result_type in ("all", "scans"):
        rows = db.scalars(
            select(Scan)
            .outerjoin(MessageScan, MessageScan.scan_id == Scan.id)
            .outerjoin(UrlScan, UrlScan.scan_id == Scan.id)
            .where(
                Scan.user_id == user.id,
                or_(
                    MessageScan.content.ilike(pattern, escape="\\"),
                    UrlScan.url_raw.ilike(pattern, escape="\\"),
                    UrlScan.url_normalized.ilike(pattern, escape="\\"),
                ),
            )
            .order_by(Scan.created_at.desc())
            .limit(_RESULT_LIMIT)
        ).all()
        scans = [
            ScanHit(
                id=scan.id,
                kind=scan.kind,
                risk_level=scan.assessment.risk_level if scan.assessment else None,
                created_at=scan.created_at,
                excerpt=scan_excerpt(scan),
            )
            for scan in rows
        ]

    if result_type in ("all", "alerts"):
        now = utcnow()
        rows = db.scalars(
            select(CommunityAlert)
            .where(
                CommunityAlert.published_at <= now,
                or_(
                    CommunityAlert.expires_at.is_(None),
                    CommunityAlert.expires_at > now,
                ),
                or_(
                    CommunityAlert.title.ilike(pattern, escape="\\"),
                    CommunityAlert.summary.ilike(pattern, escape="\\"),
                ),
            )
            .order_by(CommunityAlert.published_at.desc())
            .limit(_RESULT_LIMIT)
        ).all()
        alerts = [
            AlertHit(
                id=alert.id,
                title=alert.title,
                summary=alert.summary,
                severity=alert.severity,
                published_at=alert.published_at,
            )
            for alert in rows
        ]

    return SearchResponse(
        query=normalized,
        lessons=lessons,
        scans=scans,
        alerts=alerts,
        total=len(lessons) + len(scans) + len(alerts),
    )
