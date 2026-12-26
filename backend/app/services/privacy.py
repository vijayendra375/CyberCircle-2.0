"""Privacy centre data operations: overview, export and deletion (feature 38)."""

from datetime import UTC, datetime

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models.community import CommunityReport, ReportCluster
from app.models.learning import LessonProgress, QuizAttempt
from app.models.scan import Scan
from app.models.user import User, UserSession
from app.schemas.privacy import DeleteDataResult, PrivacyOverview
from app.services.profile import ensure_privacy


def overview(db: Session, user: User) -> PrivacyOverview:
    privacy = ensure_privacy(db, user)
    stored_scans = (
        db.scalar(select(func.count(Scan.id)).where(Scan.user_id == user.id)) or 0
    )
    stored_reports = (
        db.scalar(
            select(func.count(CommunityReport.id)).where(
                CommunityReport.reporter_user_id == user.id
            )
        )
        or 0
    )
    active_sessions = (
        db.scalar(
            select(func.count(UserSession.id)).where(UserSession.user_id == user.id)
        )
        or 0
    )
    return PrivacyOverview(
        settings={
            "ai_explanations_enabled": privacy.ai_explanations_enabled,
            "community_sharing": privacy.community_sharing,
            "retention_months": privacy.retention_months,
            "updated_at": privacy.updated_at,
        },
        stored_scans=stored_scans,
        stored_reports=stored_reports,
        active_sessions=active_sessions,
        retention_note=(
            f"Your scans are kept for up to {privacy.retention_months} months. "
            "Retention cleanup is run manually in this demonstration (see README)."
        ),
    )


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def export_data(db: Session, user: User) -> dict:
    privacy = ensure_privacy(db, user)
    scans = db.scalars(
        select(Scan)
        .where(Scan.user_id == user.id)
        .order_by(Scan.created_at.desc())
    ).all()

    exported_scans = []
    for scan in scans:
        entry: dict = {
            "id": scan.id,
            "kind": scan.kind.value,
            "status": scan.status.value,
            "created_at": _iso(scan.created_at),
        }
        if scan.message_scan:
            entry["message"] = {
                "language": scan.message_scan.language.value,
                "content": scan.message_scan.content,
            }
        if scan.url_scan:
            entry["url"] = scan.url_scan.url_raw
        if scan.assessment:
            entry["assessment"] = {
                "risk_score": scan.assessment.risk_score,
                "risk_level": scan.assessment.risk_level.value,
                "confidence": scan.assessment.confidence,
                "explanation": scan.assessment.explanation_text,
            }
        entry["findings"] = [
            {
                "rule_id": finding.rule_id,
                "category": finding.category.value,
                "title": finding.title,
                "severity": finding.severity.value,
                "weight": finding.weight,
            }
            for finding in scan.findings
        ]
        exported_scans.append(entry)

    progress = db.scalars(
        select(LessonProgress).where(LessonProgress.user_id == user.id)
    ).all()

    return {
        "exported_at": _iso(datetime.now(UTC)),
        "account": {
            "id": user.id,
            "email": user.email,
            "display_name": user.display_name,
            "role": user.role.value,
            "preferred_language": user.preferred_language.value,
        },
        "privacy_settings": {
            "ai_explanations_enabled": privacy.ai_explanations_enabled,
            "community_sharing": privacy.community_sharing,
            "retention_months": privacy.retention_months,
        },
        "scans": exported_scans,
        "lesson_progress": [
            {
                "lesson_id": row.lesson_id,
                "status": row.status.value,
                "best_score": row.best_score,
            }
            for row in progress
        ],
    }


def delete_user_data(db: Session, user: User) -> DeleteDataResult:
    """Delete the account and all user-owned content (scans, learning, reports, sessions).

    Audit rows are kept for accountability but their ``user_id`` is set to NULL by
    the foreign key; the calling endpoint records a hash of the email so repeated
    abuse can still be traced without retaining the address.
    """
    user_id = user.id
    # Cluster aggregates must stay truthful after this user's submissions are
    # removed (cross-phase fix: sizes/representatives were left stale before).
    affected_cluster_ids = list(
        db.scalars(
            select(CommunityReport.cluster_id).where(
                CommunityReport.reporter_user_id == user_id,
                CommunityReport.cluster_id.isnot(None),
            )
        ).all()
    )
    deleted_scans = (
        db.execute(delete(Scan).where(Scan.user_id == user_id)).rowcount or 0
    )
    db.execute(delete(LessonProgress).where(LessonProgress.user_id == user_id))
    db.execute(delete(QuizAttempt).where(QuizAttempt.user_id == user_id))
    deleted_reports = (
        db.execute(
            delete(CommunityReport).where(CommunityReport.reporter_user_id == user_id)
        ).rowcount
        or 0
    )
    for cluster_id in affected_cluster_ids:
        cluster = db.get(ReportCluster, cluster_id)
        if cluster is None:
            continue
        remaining = db.scalars(
            select(CommunityReport)
            .where(CommunityReport.cluster_id == cluster_id)
            .order_by(CommunityReport.submitted_at.asc(), CommunityReport.id.asc())
        ).all()
        cluster.size = len(remaining)
        cluster.representative_report_id = remaining[0].id if remaining else None
    revoked_sessions = (
        db.execute(delete(UserSession).where(UserSession.user_id == user_id)).rowcount
        or 0
    )
    # Privacy settings and any remaining rows cascade via ON DELETE CASCADE.
    db.execute(delete(User).where(User.id == user_id))
    db.flush()
    return DeleteDataResult(
        deleted_scans=deleted_scans,
        deleted_reports=deleted_reports,
        revoked_sessions=revoked_sessions,
        account_deleted=True,
    )
