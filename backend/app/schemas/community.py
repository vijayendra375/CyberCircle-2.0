"""Pydantic contracts for community reports, moderation and alerts (Phase 5).

Field shapes follow the agreed frontend contract in
``frontend/src/lib/community-api.ts`` (OpenCode B) and the feature
specifications (features 33-37). Pagination is offset-based
(``items``/``total``/``page``) per the client contract; the page size is
fixed server-side and the page number is bounded.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.models.enums import ReportStatus, Severity
from app.schemas.common import UtcDateTime

# Closed submission category list: exactly the values the frontend offers
# (community-api.ts REPORT_CATEGORIES) and the seeded demo data uses.
ReportCategory = Literal[
    "impersonation",
    "payment_pressure",
    "suspicious_links",
    "credential_request",
    "urgency",
    "other",
]

ALIAS_PATTERN = r"^[A-Za-z0-9 _-]+$"


class ReportSubmission(BaseModel):
    """POST /community/reports body (feature 33).

    The original description is never stored: the service redacts it before
    persistence (feature 33-A2). The alias is optional; when absent the
    service generates a pseudonymous one (no account linkage).
    """

    category: ReportCategory
    description: str = Field(min_length=1, max_length=2000)
    alias: str | None = Field(
        default=None, min_length=3, max_length=60, pattern=ALIAS_PATTERN
    )

    @field_validator("description")
    @classmethod
    def _description_not_whitespace_only(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Description must not be whitespace-only.")
        return value


class ReportSubmissionResult(BaseModel):
    report_id: int
    status: ReportStatus
    cluster_id: int | None = None
    message: str | None = None


class MyReportItem(BaseModel):
    id: int
    category: str
    status: ReportStatus
    submitted_at: UtcDateTime
    cluster_label: str | None = None
    cluster_size: int | None = None


class MyReportsResponse(BaseModel):
    """GET /community/reports/mine — the caller's own submissions.

    Latest first, capped server-side (no pagination in the agreed client
    contract). Own reports only; never another user's submissions.
    """

    reports: list[MyReportItem]


class AlertItem(BaseModel):
    """A PUBLIC, moderator-approved alert (feature 37).

    `stale` is computed server-side (past `expires_at`); stale alerts are
    labelled, never silently presented as current. Submitter identities and
    private report content are never part of this shape.
    """

    id: int
    title: str
    summary: str
    severity: Severity
    category: str
    cluster_size: int
    published_at: UtcDateTime
    expires_at: UtcDateTime | None = None
    stale: bool


class AlertPage(BaseModel):
    items: list[AlertItem]
    total: int
    page: int


class ModerationQueueItem(BaseModel):
    """Moderator view of one queued report (feature 36-A1).

    Redacted content only — originals are never stored or returned. No
    submitter linkage (no user id, no IP, no email).
    """

    id: int
    alias: str
    category: str
    content_redacted: str
    submitted_at: UtcDateTime
    cluster_label: str | None = None
    cluster_size: int | None = None


class ModerationQueuePage(BaseModel):
    items: list[ModerationQueueItem]
    total: int
    page: int


class ModerationDecisionRequest(BaseModel):
    """POST /community/moderation/{id}/decision body (feature 36).

    The note is an internal moderation note (max 500 chars); it is audited
    by reference only and is NEVER exposed through public APIs. Alert
    severity is derived server-side from the report category (documented
    map in services/community.py) — the client contract carries no severity
    input.
    """

    action: Literal["approve", "reject"]
    note: str | None = Field(default=None, max_length=500)


class ModerationDecisionResult(BaseModel):
    id: int
    status: ReportStatus
    alert_id: int | None = None


class DeleteConfirmRequest(BaseModel):
    """Body for owner deletion of a submission (feature 35-A3)."""

    confirm: bool


class DeleteResult(BaseModel):
    deleted: bool
