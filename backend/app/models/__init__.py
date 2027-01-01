"""ORM models. Importing this package registers all tables on Base.metadata."""

from app.models.community import CommunityAlert, CommunityReport, ReportCluster
from app.models.enums import (
    AiStatus,
    EvidenceClass,
    ExplanationSource,
    FindingCategory,
    Freshness,
    Language,
    LessonStatus,
    ReportStatus,
    RiskLevel,
    Role,
    ScanKind,
    ScanStatus,
    Severity,
)
from app.models.learning import Lesson, LessonProgress, QuizAttempt, QuizQuestion
from app.models.scan import Evidence, Finding, MessageScan, RiskAssessment, Scan, UrlScan
from app.models.security import RateLimitBucket
from app.models.threat import ThreatItem
from app.models.user import AuditLog, PrivacySettings, User, UserSession

__all__ = [
    "AiStatus",
    "AuditLog",
    "CommunityAlert",
    "CommunityReport",
    "Evidence",
    "EvidenceClass",
    "ExplanationSource",
    "Finding",
    "FindingCategory",
    "Freshness",
    "Language",
    "Lesson",
    "LessonProgress",
    "LessonStatus",
    "MessageScan",
    "PrivacySettings",
    "QuizAttempt",
    "QuizQuestion",
    "RateLimitBucket",
    "ReportCluster",
    "ReportStatus",
    "RiskAssessment",
    "RiskLevel",
    "Role",
    "Scan",
    "ScanKind",
    "ScanStatus",
    "Severity",
    "ThreatItem",
    "UrlScan",
    "User",
    "UserSession",
]
