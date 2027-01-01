"""Integration tests: Privacy and Security Centre (feature 38)."""

from datetime import timedelta

from sqlalchemy import func, select

from app.core.security import hash_token
from app.core.time import utcnow
from app.models.community import CommunityAlert, CommunityReport
from app.models.enums import ReportStatus
from app.models.learning import Lesson, LessonProgress, QuizAttempt
from app.models.scan import Evidence, Finding, MessageScan, RiskAssessment, Scan, UrlScan
from app.models.user import AuditLog, PrivacySettings, User, UserSession
from conftest import (
    API,
    PARENT_EMAIL,
    PARENT_PASSWORD,
    STUDENT_EMAIL,
    STUDENT_PASSWORD,
)

PASSWORD_HASH_MARKER = "$2b$"


def _student(app):
    with app.state.db.session() as db:
        return db.scalar(select(User).where(User.email == STUDENT_EMAIL))


def _count(db, model, *conditions):
    return db.scalar(select(func.count()).select_from(model).where(*conditions))


def test_privacy_endpoints_require_authentication(anon):
    assert anon.get(f"{API}/privacy").status_code == 401
    assert anon.get(f"{API}/privacy/export").status_code == 401
    assert (
        anon.put(
            f"{API}/privacy",
            json={
                "ai_explanations_enabled": False,
                "community_sharing": True,
                "retention_months": 3,
            },
        ).status_code
        == 401
    )
    assert anon.post(f"{API}/privacy/delete", json={"confirm": True}).status_code == 401


def test_pri¶»§q«^