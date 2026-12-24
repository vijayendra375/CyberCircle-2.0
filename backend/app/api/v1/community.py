"""Community Threat Radar endpoints (features 33, 35, 37).

Moderation routes live in ``app.api.v1.moderation`` under the same
``/community/moderation`` prefix (feature 36). All routes require a session;
unsafe methods are CSRF-protected and rate-limited by the /community route
class (``middleware._route_class``). Response shapes follow the agreed
frontend contract (``frontend/src/lib/community-api.ts``).
"""

from fastapi import APIRouter, Depends, Query
from fastapi import status as http_status
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth, get_db
from app.core.errors import ValidationFailed
from app.schemas.community import (
    AlertPage,
    DeleteConfirmRequest,
    DeleteResult,
    MyReportsResponse,
    ReportCategory,
    ReportSubmission,
    ReportSubmissionResult,
)
from app.services import community as community_service

router = APIRouter(prefix="/community", tags=["community"])


@router.post(
    "/reports",
    response_model=ReportSubmissionResult,
    status_code=http_status.HTTP_201_CREATED,
)
def submit_report(
    payload: ReportSubmission,
    ctx: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
) -> ReportSubmissionResult:
    """Feature 33: submit a report (alias-based, PII redacted server-side).

    The original description is never stored; the report enters the pending
    queue and is invisible publicly until a moderator approves it.
    """
    report, cluster = community_service.submit_report(
        db,
        ctx.user,
        category=payload.category,
        description=payload.description,
        alias=payload.alias,
    )
    return ReportSubmissionResult(
        report_id=report.id,
        status=report.status,
        cluster_id=cluster.id,
        message=(
            "Report received. A moderator will review it; it is not public "
            "until approved."
        ),
    )


@router.get("/reports/mine", response_model=MyReportsResponse)
def my_reports(
    ctx: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
) -> MyReportsResponse:
    """Feature 35: the caller's own submissions (owner-scoped, capped)."""
    return community_service.list_my_reports(db, ctx.user)


@router.delete("/reports/{report_id}", response_model=DeleteResult)
def delete_report(
    report_id: int,
    payload: DeleteConfirmRequest,
    ctx: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
) -> DeleteResult:
    """Feature 35-A3: owner-only deletion of a submission.

    Non-owners get 404 (no existence oracle, consistent with scan detail).
    Deleting an approved report also removes its public alert (cascade).
    """
    if not payload.confirm:
        raise ValidationFailed(
            "Deletion requires explicit confirmation.",
            details=[{"field": "confirm", "issue": "Set confirm=true to proceed."}],
        )
    community_service.delete_own_report(db, ctx.user, report_id)
    return DeleteResult(deleted=True)


@router.get("/alerts", response_model=AlertPage)
def list_alerts(
    page: int = Query(default=1, ge=1),
    category: ReportCategory | None = Query(default=None),
    q: str | None = Query(default=None, min_length=2, max_length=100),
    ctx: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
) -> AlertPage:
    """Feature 37: PUBLIC verified alerts only (approved items).

    Pending/rejected reports structurally cannot appear here. Each item
    carries the server-computed ``stale`` flag (37-A2).
    """
    return community_service.list_public_alerts(
        db, page=page, category=category, query=q
    )
