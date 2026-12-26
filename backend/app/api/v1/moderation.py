"""Moderation endpoints (feature 36) — moderator/admin only.

Mounted under ``/community/moderation`` per the agreed frontend contract.
The role gate is the ``require_role`` dependency (403 + audit ``authz.denied``
on denial, SECURITY_STANDARD §1); decisions are CSRF-protected and
rate-limited (community route class). Queue items expose redacted content
only — originals are never stored, and submitter linkage never leaves the
service layer.
"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_db, require_role
from app.models.enums import ReportStatus, Role
from app.schemas.community import (
    ModerationDecisionRequest,
    ModerationDecisionResult,
    ModerationQueuePage,
    ReportCategory,
)
from app.services import community as community_service

router = APIRouter(prefix="/community/moderation", tags=["moderation"])

_moderator = require_role(Role.moderator, Role.admin)


@router.get("/queue", response_model=ModerationQueuePage)
def moderation_queue(
    page: int = Query(default=1, ge=1),
    status: ReportStatus = Query(default=ReportStatus.pending),
    category: ReportCategory | None = Query(default=None),
    ctx: AuthContext = Depends(_moderator),
    db: Session = Depends(get_db),
) -> ModerationQueuePage:
    """Feature 36-A1: pending (or filtered) moderation queue."""
    return community_service.list_moderation_queue(
        db, page=page, status=status, category=category
    )


@router.post("/{report_id}/decision", response_model=ModerationDecisionResult)
def moderate_report(
    report_id: int,
    payload: ModerationDecisionRequest,
    ctx: AuthContext = Depends(_moderator),
    db: Session = Depends(get_db),
) -> ModerationDecisionResult:
    """Feature 36: approve/reject with an optional internal note.

    Idempotent for a repeated identical decision; 409 for a conflicting
    decision on an already-decided report; approve creates exactly one
    public alert. Audited without content or note text.
    """
    return community_service.moderate_report(
        db, ctx.user, report_id, action=payload.action, note=payload.note
    )
