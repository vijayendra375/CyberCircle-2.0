"""Tests for the manual retention cleanup (feature 38 / feature 4 A4)."""

from datetime import timedelta

from sqlalchemy import select

from app.core.time import utcnow
from app.db.cleanup import cleanup_expired_scans
from app.models.enums import (
    EvidenceClass,
    FindingCategory,
    Language,
    RiskLevel,
    ScanKind,
    ScanStatus,
    Severity,
)
from app.models.scan import Evidence, Finding, MessageScan, RiskAssessment, Scan
from app.models.user import PrivacySettings, User
from conftest import PARENT_EMAIL, STUDENT_EMAIL


def _user_id(db, email: str) -> int:
    return db.scalar(select(User.id).where(User.email == email))


def _add_scan(db, user_id: int, created_at, *, children: bool = False) -> Scan:
    scan = Scan(
        user_id=user_id,
        kind=ScanKind.message,
        status=ScanStatus.completed,
        created_at=created_at,
    )
    db.add(scan)
    db.flush()
    if children:
        db.add(
            MessageScan(
                scan_id=scan.id,
                language=Language.en,
                content="Retention test message.",
                content_hash=f"retention-test-{scan.id}",
                char_count=23,
            )
        )
        finding = Finding(
            scan_id=scan.id,
            rule_id=f"TEST.RETENTION.{scan.id}",
            category=FindingCategory.other,
            title="Retention test finding",
            description="Synthetic finding for retention tests.",
            severity=Severity.low,
  ¶»§q«^