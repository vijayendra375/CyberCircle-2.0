"""Tests for the manual retention cleanup (feature 38 / feature 4 A4)."""

from datetime import timedelta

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
from sqlalchemy import select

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
            weight=0,
        )
        db.add(finding)
        db.flush()
        db.add(
            Evidence(
                scan_id=scan.id,
                finding_id=finding.id,
                evidence_class=EvidenceClass.direct_observation,
                snippet="synthetic evidence",
            )
        )
        db.add(
            RiskAssessment(
                scan_id=scan.id,
                risk_score=0,
                risk_level=RiskLevel.low,
                confidence=0.5,
                explanation_text="Synthetic assessment.",
            )
        )
    return scan


def test_cleanup_uses_each_users_own_retention_months(app):
    now = utcnow()
    with app.state.db.session() as db:
        student_id = _user_id(db, STUDENT_EMAIL)
        parent_id = _user_id(db, PARENT_EMAIL)

        # Student chose 3 months (90 days); parent keeps the 12-month default (360 days).
        db.get(PrivacySettings, student_id).retention_months = 3
        assert db.get(PrivacySettings, parent_id).retention_months == 12

        student_old = _add_scan(db, student_id, now - timedelta(days=400), children=True)
        student_boundary_old = _add_scan(db, student_id, now - timedelta(days=90, minutes=5))
        student_fresh = _add_scan(db, student_id, now - timedelta(days=89, hours=23))
        student_old_id = student_old.id
        db.flush()
        finding_id = db.scalar(
            select(Finding.id).where(Finding.scan_id == student_old_id)
        )
        assert finding_id is not None

        parent_old = _add_scan(db, parent_id, now - timedelta(days=400))
        parent_mid = _add_scan(db, parent_id, now - timedelta(days=200))
        parent_old_id, parent_mid_id = parent_old.id, parent_mid.id
        db.commit()

        deleted_student = (student_old.id, student_boundary_old.id)
        assert student_fresh.id not in deleted_student

        result = cleanup_expired_scans(db)
        # 2 student scans + 1 parent scan (older than 360 days) were removed.
        assert result == {"deleted_scans": 3}

        remaining_student = set(
            db.scalars(select(Scan.id).where(Scan.user_id == student_id)).all()
        )
        remaining_parent = set(
            db.scalars(select(Scan.id).where(Scan.user_id == parent_id)).all()
        )
        assert student_fresh.id in remaining_student
        assert not remaining_student & set(deleted_student)
        assert parent_old_id not in remaining_parent
        assert parent_mid_id in remaining_parent

        # Child rows of a deleted scan were cascaded away.
        assert db.get(Scan, student_old_id) is None
        assert db.scalar(select(MessageScan).where(MessageScan.scan_id == student_old_id)) is None
        assert db.scalar(select(Finding).where(Finding.scan_id == student_old_id)) is None
        assert db.scalar(select(Evidence).where(Evidence.scan_id == student_old_id)) is None
        assert (
            db.scalar(select(RiskAssessment).where(RiskAssessment.scan_id == student_old_id))
            is None
        )

        # The seeded scans (0-8 days old) are all kept: 6 student + 2 added fresh/parent mid.
        assert len(remaining_student) == 7
        assert len(remaining_parent) == 1

        # Idempotent: a second run finds nothing to delete.
        assert cleanup_expired_scans(db) == {"deleted_scans": 0}


def test_cleanup_defaults_to_twelve_months_without_a_privacy_row(app):
    now = utcnow()
    with app.state.db.session() as db:
        parent_id = _user_id(db, PARENT_EMAIL)
        db.delete(db.get(PrivacySettings, parent_id))
        db.flush()

        old = _add_scan(db, parent_id, now - timedelta(days=365))
        kept = _add_scan(db, parent_id, now - timedelta(days=300))
        old_id, kept_id = old.id, kept.id
        db.commit()

        assert cleanup_expired_scans(db) == {"deleted_scans": 1}
        assert db.get(Scan, old_id) is None
        assert db.get(Scan, kept_id) is not None
