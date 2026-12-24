"""Dashboard summary builder (feature 1)."""

from datetime import timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.time import utcnow
from app.models.community import CommunityAlert
from app.models.enums import RiskLevel
from app.models.scan import RiskAssessment, Scan
from app.models.user import User
from app.schemas.dashboard import (
    AlertItem,
    DashboardSummary,
    LearningSummary,
    RiskDistribution,
    ScanListItem,
    WeeklyPoint,
)
from app.services import academy as academy_service
from app.services.excerpts import scan_excerpt


def _scan_item(scan: Scan) -> ScanListItem:
    assessment = scan.assessment
    return ScanListItem(
        id=scan.id,
        kind=scan.kind,
        risk_level=assessment.risk_level if assessment else None,
        risk_score=assessment.risk_score if assessment else None,
        excerpt=scan_excerpt(scan),
        created_at=scan.created_at,
    )


def build_dashboard(db: Session, user: User) -> DashboardSummary:
    now = utcnow()
    since_7d = now - timedelta(days=7)
    since_30d = now - timedelta(days=30)

    scans_7d = (
        db.scalar(
            select(func.count(Scan.id)).where(
                Scan.user_id == user.id, Scan.created_at >= since_7d
            )
        )
        or 0
    )
    scans_30d = (
        db.scalar(
            select(func.count(Scan.id)).where(
                Scan.user_id == user.id, Scan.created_at >= since_30d
            )
        )
        or 0
    )
    avg_risk = db.scalar(
        select(func.avg(RiskAssessment.risk_score))
        .join(Scan, RiskAssessment.scan_id == Scan.id)
        .where(Scan.user_id == user.id, Scan.created_at >= since_30d)
    )

    recent = db.scalars(
        select(Scan)
        .where(Scan.user_id == user.id)
        .order_by(Scan.created_at.desc(), Scan.id.desc())
        .limit(5)
    ).all()

    # Weekly activity: last 7 calendar days (UTC), zero-filled.
    week_start = (now - timedelta(days=6)).date()
    week_scans = db.scalars(
        select(Scan).where(Scan.user_id == user.id, Scan.created_at >= since_7d)
    ).all()
    buckets: dict[str, int] = {}
    for scan in week_scans:
        key = scan.created_at.date().isoformat()
        buckets[key] = buckets.get(key, 0) + 1
    weekly = []
    for offset in range(7):
        day = (week_start + timedelta(days=offset)).isoformat()
        weekly.append(WeeklyPoint(date=day, count=buckets.get(day, 0)))

    # Risk distribution over 30 days.
    distribution = RiskDistribution()
    rows = db.execute(
        select(RiskAssessment.risk_level, func.count(RiskAssessment.id))
        .join(Scan, RiskAssessment.scan_id == Scan.id)
        .where(Scan.user_id == user.id, Scan.created_at >= since_30d)
        .group_by(RiskAssessment.risk_level)
    ).all()
    counts = {level: count for level, count in rows}
    distribution.low = counts.get(RiskLevel.low, 0)
    distribution.medium = counts.get(RiskLevel.medium, 0)
    distribution.high = counts.get(RiskLevel.high, 0)
    distribution.critical = counts.get(RiskLevel.critical, 0)

    # Learning numbers come from the academy progress service (A6: ONE
    # source of truth, shared with GET /academy/progress). English-only
    # counting lives inside that service (D-024).
    learning_summary = academy_service.progress_summary(db, user)

    alerts = db.scalars(
        select(CommunityAlert)
        .where(
            CommunityAlert.published_at <= now,
            or_(
                CommunityAlert.expires_at.is_(None),
                CommunityAlert.expires_at > now,
            ),
        )
        .order_by(CommunityAlert.published_at.desc())
        .limit(4)
    ).all()

    return DashboardSummary(
        scans_7d=scans_7d,
        scans_30d=scans_30d,
        avg_risk_score=round(float(avg_risk), 1) if avg_risk is not None else None,
        recent_scans=[_scan_item(scan) for scan in recent],
        weekly_activity=weekly,
        risk_distribution=distribution,
        learning=LearningSummary(
            completed=learning_summary["lessons_completed"],
            total=learning_summary["lessons_total"],
            percent=learning_summary["percent"],
        ),
        active_alerts=[
            AlertItem(
                id=alert.id,
                title=alert.title,
                category=alert.report.category if alert.report else "community",
                severity=alert.severity,
                published_at=alert.published_at,
            )
            for alert in alerts
        ],
    )
