"""Community report workflow service (features 33, 35, 36, 37).

Pipeline (feature 33): opt-in gate -> deterministic PII redaction ->
content-hash dedupe -> deterministic similarity clustering -> persist as
``pending`` (never public before moderation).

Moderation (feature 36): role-gated at the router layer (``require_role``);
this service applies decisions transactionally — approve creates exactly one
public alert (feature 37), reject keeps the report private permanently. A
repeat of the same decision is idempotent (no duplicate alert); a
conflicting decision on an already-decided report is a 409 conflict. Every
decision is audit-logged WITHOUT content or notes.

Privacy (feature 35): the original description is never stored — only the
redacted form. Public shapes never carry submitter linkage (no user id, no
IP, no email) and never carry moderation notes. Owners may delete their own
submissions; non-owners get 404 (no existence oracle, consistent with the
scan-detail pattern).

Pagination follows the agreed frontend contract (community-api.ts): fixed
page size, bounded page number, ``total`` for UI page controls.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UpstreamUnavailableError,
    ValidationFailed,
)
from app.core.time import as_aware, utcnow
from app.models.community import CommunityAlert, CommunityReport, ReportCluster
from app.models.enums import ReportStatus, Severity
from app.models.user import User
from app.schemas.community import (
    AlertItem,
    AlertPage,
    ModerationDecisionResult,
    ModerationQueueItem,
    ModerationQueuePage,
    MyReportItem,
    MyReportsResponse,
    ReportCategory,
)
from app.services.audit import record_audit
from app.services.clustering import best_cluster_match, derive_label, tokenize
from app.services.content_safety import FLAGGED, ContentSafetyError, screen_text
from app.services.profile import ensure_privacy
from app.services.redaction import redact
from app.services.search import escape_like

PAGE_SIZE = 20
PAGE_MAX = 1000
MY_REPORTS_LIMIT = 100
QUERY_MIN_LENGTH = 2
QUERY_MAX_LENGTH = 100

# Alert lifecycle (feature 37-A2): published alerts expire after 30 days;
# expired alerts stay labelled ("stale"), never silently current. The seeded
# demo alerts use the same ~30-day window.
ALERT_VALIDITY_DAYS = 30

SUMMARY_MAX_CHARS = 400
TITLE_MAX_CHARS = 200

# Feature 36: the client contract carries no severity input, so alert
# severity is derived deterministically from the report category. This is a
# documented heuristic prior — never described as calibrated accuracy.
SEVERITY_BY_CATEGORY: dict[str, Severity] = {
    "credential_request": Severity.high,
    "payment_pressure": Severity.high,
    "impersonation": Severity.high,
    "urgency": Severity.medium,
    "suspicious_links": Severity.medium,
    "other": Severity.low,
}

_DUPLICATE_MESSAGE = (
    "This exact report has already been submitted. Moderators review every "
    "submission; duplicate reports are not accepted."
)


def _normalize_for_hash(redacted: str) -> str:
    """Whitespace-collapsed, lowercased redacted text (dedupe key input)."""
    return " ".join(redacted.split()).lower()


def _content_hash(redacted: str) -> str:
    """SHA-256 of the normalized REDACTED text.

    Hashing the redacted form (not the raw input) makes dedupe robust: two
    submissions of the same scam text carrying different PII redact
    identically, so they collide on the same hash. The raw text is never
    stored and never hashed at rest.
    """
    return hashlib.sha256(_normalize_for_hash(redacted).encode("utf-8")).hexdigest()


def _generate_alias() -> str:
    """Pseudonymous alias for submitters who skip the alias field.

    Random per submission and NOT derived from the account, so no linkage
    to a real identity is possible (feature 35-A2).
    """
    return f"reporter-{secrets.token_hex(4)}"


def _validate_page(page: int) -> int:
    if page < 1 or page > PAGE_MAX:
        raise ValidationFailed(
            f"Page must be between 1 and {PAGE_MAX}.",
            details=[
                {
                    "field": "page",
                    "issue": f"Page must be between 1 and {PAGE_MAX}.",
                }
            ],
        )
    return page


def _query_pattern(query: str | None) -> str | None:
    """Bounded, escaped LIKE pattern for title/summary search."""
    if query is None:
        return None
    normalized = " ".join(query.split())
    if len(normalized) < QUERY_MIN_LENGTH:
        raise ValidationFailed(
            f"Search needs at least {QUERY_MIN_LENGTH} characters.",
            details=[{"field": "q", "issue": "Query is too short."}],
        )
    if len(normalized) > QUERY_MAX_LENGTH:
        raise ValidationFailed(
            f"Search is limited to {QUERY_MAX_LENGTH} characters.",
            details=[{"field": "q", "issue": "Query is too long."}],
        )
    return f"%{escape_like(normalized)}%"


def submit_report(
    db: Session,
    user: User,
    *,
    category: ReportCategory,
    description: str,
    alias: str | None = None,
) -> tuple[CommunityReport, ReportCluster]:
    """Validate, redact, dedupe, cluster and persist one submission.

    Returns the persisted (pending) report and its cluster. The original
    description is never stored; only the redacted form exists after this
    call. Raises ForbiddenError when community sharing is off, and
    ConflictError for duplicate submissions.
    """
    privacy = ensure_privacy(db, user)
    if not privacy.community_sharing:
        raise ForbiddenError(
            "Community sharing is turned off in your Privacy settings. "
            "Enable it to submit community reports."
        )

    redacted = redact(description)
    digest = _content_hash(redacted)
    existing = db.scalar(select(CommunityReport.id).where(CommunityReport.content_hash == digest))
    if existing is not None:
        raise ConflictError(_DUPLICATE_MESSAGE)

    report = CommunityReport(
        alias=alias if alias else _generate_alias(),
        reporter_user_id=user.id,
        category=category,
        content_redacted=redacted,
        content_hash=digest,
        status=ReportStatus.pending,
    )
    db.add(report)
    try:
        db.flush()
    except IntegrityError:
        # Unique content_hash backstop (e.g. a concurrent duplicate).
        db.rollback()
        raise ConflictError(_DUPLICATE_MESSAGE) from None

    # Deterministic clustering (feature 34): join the best same-category
    # cluster at/above the documented threshold, else create one. Candidates
    # are the member reports of existing clusters; ties resolve to the lowest
    # cluster id inside best_cluster_match (order-independent).
    rows = db.execute(
        select(ReportCluster.id, CommunityReport.content_redacted)
        .join(CommunityReport, CommunityReport.cluster_id == ReportCluster.id)
        .where(
            CommunityReport.category == category,
            CommunityReport.cluster_id.isnot(None),
        )
    ).all()
    candidates = [(cluster_id, tokenize(content)) for cluster_id, content in rows]
    best = best_cluster_match(tokenize(redacted), candidates)
    if best is None:
        cluster = ReportCluster(
            label=derive_label(redacted), size=1, representative_report_id=report.id
        )
        db.add(cluster)
        db.flush()
        report.cluster_id = cluster.id
    else:
        cluster = db.get(ReportCluster, best)
        if cluster is None:  # defensive: candidate rows just came from the DB
            cluster = ReportCluster(
                label=derive_label(redacted),
                size=1,
                representative_report_id=report.id,
            )
            db.add(cluster)
            db.flush()
            report.cluster_id = cluster.id
        else:
            cluster.size += 1
            report.cluster_id = cluster.id

    record_audit(
        db,
        "community.report.submit",
        user_id=user.id,
        target_type="community_report",
        target_id=report.id,
        outcome="success",
        detail={
            "category": category,
            "cluster_id": report.cluster_id,
            "alias_generated": alias is None,
        },
    )
    db.commit()
    return report, cluster


def list_my_reports(db: Session, user: User) -> MyReportsResponse:
    """The caller's own submissions (latest first, capped). Never others'."""
    rows = db.scalars(
        select(CommunityReport)
        .where(CommunityReport.reporter_user_id == user.id)
        .order_by(CommunityReport.submitted_at.desc(), CommunityReport.id.desc())
        .limit(MY_REPORTS_LIMIT)
    ).all()
    items = [
        MyReportItem(
            id=row.id,
            category=row.category,
            status=row.status,
            submitted_at=row.submitted_at,
            cluster_label=row.cluster.label if row.cluster is not None else None,
            cluster_size=row.cluster.size if row.cluster is not None else None,
        )
        for row in rows
    ]
    return MyReportsResponse(reports=items)


def delete_own_report(db: Session, user: User, report_id: int) -> None:
    """Owner-only deletion (feature 35-A3). 404 for non-owners (no oracle).

    Deleting a report cascades its public alert (if any) out of the public
    endpoints; cluster size and representative are recomputed so aggregate
    views stay truthful.
    """
    report = db.get(CommunityReport, report_id)
    if report is None or report.reporter_user_id != user.id:
        raise NotFoundError("Report not found.")
    cluster_id = report.cluster_id
    db.delete(report)
    db.flush()
    if cluster_id is not None:
        cluster = db.get(ReportCluster, cluster_id)
        if cluster is not None:
            remaining = db.scalars(
                select(CommunityReport)
                .where(CommunityReport.cluster_id == cluster_id)
                .order_by(CommunityReport.submitted_at.asc(), CommunityReport.id.asc())
            ).all()
            cluster.size = len(remaining)
            cluster.representative_report_id = remaining[0].id if remaining else None
    record_audit(
        db,
        "community.report.delete",
        user_id=user.id,
        target_type="community_report",
        target_id=report_id,
        outcome="success",
        detail={"cluster_id": cluster_id},
    )
    db.commit()


def list_public_alerts(
    db: Session,
    *,
    page: int,
    category: ReportCategory | None,
    query: str | None,
) -> AlertPage:
    """PUBLIC verified alerts only (feature 37).

    Only approved reports ever produce alert rows, so pending/rejected
    reports can never leak here. Each item carries the server-computed
    ``stale`` flag (past expiry) so the UI labels stale alerts instead of
    silently presenting them as current (37-A2). Submitter identity, private
    content and moderation notes are structurally absent from this shape.
    """
    page = _validate_page(page)
    pattern = _query_pattern(query)
    now = utcnow()
    stmt = (
        select(CommunityAlert)
        .join(CommunityReport, CommunityAlert.report_id == CommunityReport.id)
        .where(CommunityAlert.published_at <= now)
    )
    if category is not None:
        stmt = stmt.where(CommunityReport.category == category)
    if pattern is not None:
        stmt = stmt.where(
            or_(
                CommunityAlert.title.ilike(pattern, escape="\\"),
                CommunityAlert.summary.ilike(pattern, escape="\\"),
            )
        )
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(CommunityAlert.published_at.desc(), CommunityAlert.id.desc())
        .offset((page - 1) * PAGE_SIZE)
        .limit(PAGE_SIZE)
    ).all()
    items = [
        AlertItem(
            id=alert.id,
            title=alert.title,
            summary=alert.summary,
            severity=alert.severity,
            category=alert.report.category,
            cluster_size=(
                alert.report.cluster.size
                if alert.report is not None and alert.report.cluster is not None
                else 0
            ),
            published_at=alert.published_at,
            expires_at=alert.expires_at,
            stale=(alert.expires_at is not None and as_aware(alert.expires_at) <= now),
        )
        for alert in rows
    ]
    return AlertPage(items=items, total=total, page=page)


def list_moderation_queue(
    db: Session,
    *,
    page: int,
    status: ReportStatus,
    category: ReportCategory | None,
) -> ModerationQueuePage:
    """Moderator queue (feature 36-A1): redacted content + cluster context.

    Oldest submissions first (queue fairness). Never exposes submitter
    linkage; originals do not exist (never stored).
    """
    page = _validate_page(page)
    stmt = select(CommunityReport).where(CommunityReport.status == status)
    if category is not None:
        stmt = stmt.where(CommunityReport.category == category)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(CommunityReport.submitted_at.asc(), CommunityReport.id.asc())
        .offset((page - 1) * PAGE_SIZE)
        .limit(PAGE_SIZE)
    ).all()
    items = [
        ModerationQueueItem(
            id=row.id,
            alias=row.alias,
            category=row.category,
            content_redacted=row.content_redacted,
            submitted_at=row.submitted_at,
            cluster_label=row.cluster.label if row.cluster is not None else None,
            cluster_size=row.cluster.size if row.cluster is not None else None,
        )
        for row in rows
    ]
    return ModerationQueuePage(items=items, total=total, page=page)


def moderate_report(
    db: Session,
    moderator: User,
    report_id: int,
    *,
    action: str,
    note: str | None,
) -> ModerationDecisionResult:
    """Apply one moderation decision transactionally (feature 36).

    Idempotent for a repeated identical decision; 409 for a conflicting
    decision on an already-decided report; approve creates exactly one alert
    (unique report_id constraint is the database backstop). Audited without
    content or note text.

    Concurrency safety: the report row is locked with ``SELECT ... FOR UPDATE``
    before any mutation, so concurrent moderation decisions are serialized.
    After acquiring the lock the status is re-checked (another transaction may
    have just decided). The unique ``report_id`` constraint on
    ``community_alerts`` is the final backstop: if two approvals somehow race
    past the row lock, the second alert insert raises ``IntegrityError``, which
    is handled by returning the already-existing alert (idempotent) rather
    than a 500 error.
    """
    # Acquire a write lock before reading the current state. PostgreSQL's
    # SELECT FOR UPDATE below serializes competing decisions; SQLite ignores
    # FOR UPDATE, so this no-op UPDATE is also required to acquire SQLite's
    # database write lock before the read/check/mutate sequence. The status
    # value is unchanged; this is a locking operation, not a state transition.
    lock_result = db.execute(
        update(CommunityReport)
        .where(CommunityReport.id == report_id)
        .values(status=CommunityReport.status)
    )
    if lock_result.rowcount == 0:
        raise NotFoundError("Report not found.")
    row = db.execute(
        select(CommunityReport).where(CommunityReport.id == report_id).with_for_update()
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Report not found.")
    current = row.status
    target = ReportStatus.approved if action == "approve" else ReportStatus.rejected

    # Re-check under lock: another transaction may have just decided this
    # report while we were waiting for the row lock.
    if current == target:
        record_audit(
            db,
            f"moderation.{action}",
            user_id=moderator.id,
            target_type="community_report",
            target_id=row.id,
            outcome="success",
            detail={"decision": action, "idempotent": True},
        )
        db.commit()
        return ModerationDecisionResult(
            id=row.id,
            status=current,
            alert_id=row.alert.id if row.alert is not None else None,
        )
    if current in (ReportStatus.approved, ReportStatus.rejected):
        raise ConflictError(
            f"This report was already {current.value}. Decisions are final; "
            "a new report can be submitted if new information arrives."
        )

    # --- Fail-closed content-safety screening (feature 36/37) ----------------
    # Screen BEFORE any status mutation or alert creation. If screening is
    # unavailable or flags the content, the report stays pending, no alert is
    # created, and nothing is committed. The audit block entry is recorded
    # without any report content or moderation note.
    if action == "approve":
        try:
            screening = screen_text(row.content_redacted)
        except ContentSafetyError:
            record_audit(
                db,
                "moderation.content_safety.blocked",
                user_id=moderator.id,
                target_type="community_report",
                target_id=row.id,
                outcome="blocked",
                detail={"decision": "approve", "reason": "screening_unavailable"},
                commit=True,
            )
            raise UpstreamUnavailableError(
                "Content safety screening is unavailable; approval blocked.",
                details=[{"field": "action", "issue": "screening_unavailable"}],
            ) from None
        if screening.outcome == FLAGGED:
            record_audit(
                db,
                "moderation.content_safety.blocked",
                user_id=moderator.id,
                target_type="community_report",
                target_id=row.id,
                outcome="blocked",
                detail={
                    "decision": "approve",
                    "reasons": list(screening.reasons),
                },
                commit=True,
            )
            raise ValidationFailed(
                "Report content could not be approved for publication: it "
                "contains content that cannot be published as a verified alert.",
                details=[
                    {
                        "field": "action",
                        "issue": "content_flagged",
                        "reasons": list(screening.reasons),
                    }
                ],
            )

    row.status = target
    row.moderated_by = moderator.id
    row.moderation_note = note
    alert_id: int | None = None
    severity_value: str | None = None
    if action == "approve":
        now = utcnow()
        title_source = (
            row.cluster.label if row.cluster is not None else derive_label(row.content_redacted)
        )
        severity = SEVERITY_BY_CATEGORY.get(row.category, Severity.low)
        severity_value = severity.value
        alert = CommunityAlert(
            report_id=row.id,
            title=title_source[:TITLE_MAX_CHARS],
            summary=row.content_redacted[:SUMMARY_MAX_CHARS],
            severity=severity,
            published_at=now,
            expires_at=now + timedelta(days=ALERT_VALIDITY_DAYS),
        )
        db.add(alert)
        try:
            db.flush()
            alert_id = alert.id
        except IntegrityError:
            # Another transaction created an alert for this report first
            # (defence in depth; the row lock normally prevents this).
            # Roll back the failed insert, re-read the report under lock,
            # and return the existing alert idempotently. Never raise here:
            # a 500 would leak that an alert insert collided, and the
            # correct outcome is idempotent success.
            db.rollback()
            row = db.execute(
                select(CommunityReport).where(CommunityReport.id == report_id).with_for_update()
            ).scalar_one_or_none()
            if row is None:
                raise NotFoundError("Report not found.") from None
            if row.alert is not None:
                alert_id = row.alert.id
                record_audit(
                    db,
                    f"moderation.{action}",
                    user_id=moderator.id,
                    target_type="community_report",
                    target_id=row.id,
                    outcome="success",
                    detail={
                        "decision": action,
                        "idempotent": True,
                        "severity": severity_value,
                    },
                )
                db.commit()
                return ModerationDecisionResult(id=row.id, status=row.status, alert_id=alert_id)
            # IntegrityError on alert insert but no alert exists should not
            # happen (the unique constraint on report_id means an alert row
            # was inserted by the other transaction). Treat defensively as
            # a conflict so the caller can retry with a fresh read.
            raise ConflictError(
                "Alert could not be created; another decision may have been "
                "applied to this report.",
            ) from None

    record_audit(
        db,
        f"moderation.{action}",
        user_id=moderator.id,
        target_type="community_report",
        target_id=row.id,
        outcome="success",
        detail={
            "decision": action,
            "idempotent": False,
            "severity": severity_value,
        },
    )
    db.commit()
    return ModerationDecisionResult(id=row.id, status=target, alert_id=alert_id)
