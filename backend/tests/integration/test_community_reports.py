"""Integration tests: community report submission and ownership (features 33, 35).

All payloads are synthetic/fictional (reserved domains, reserved 555 numbers,
invented names). Key invariants under test: the original description is never
persisted (only the redacted form), duplicates are rejected, pending reports
are invisible publicly, ownership is enforced (404 for non-owners), and
cluster aggregates stay truthful across deletions.
"""

from sqlalchemy import func, select

from app.models.community import CommunityAlert, CommunityReport, ReportCluster
from app.models.user import AuditLog
from conftest import API, STUDENT_PASSWORD

SCAM_TEXT = (
    "You won a school scholarship! Pay a processing fee of Rs 500 via UPI to "
    "release the prize today. Contact me at clever.student@example.test or "
    "call +1 555 010 1234. My name is Rahul Sharma."
)
SCAM_TEXT_VARIANT = (
    "You won a school scholarship! Pay a processing fee of Rs 700 via UPI to "
    "release the prize today. Contact me at clever.student@example.test or "
    "call +1 555 010 1234. My name is Rahul Sharma."
)
DIFFERENT_SCAM = (
    "Bank support called and asked me to read out a one-time code to keep my "
    "account active today."
)


def _enable_sharing(client) -> None:
    response = client.put(
        f"{API}/privacy",
        json={
            "ai_explanations_enabled": True,
            "community_sharing": True,
            "retention_months": 12,
        },
    )
    assert response.status_¶»§q«^