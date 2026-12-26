"""Enumerations shared by ORM models, schemas and services."""

from enum import StrEnum


class Role(StrEnum):
    student = "student"
    parent = "parent"
    teacher = "teacher"
    moderator = "moderator"
    admin = "admin"


class Language(StrEnum):
    en = "en"
    hi = "hi"


class ScanKind(StrEnum):
    message = "message"
    url = "url"


class ScanStatus(StrEnum):
    completed = "completed"
    failed = "failed"


class RiskLevel(StrEnum):
    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"


class Severity(StrEnum):
    info = "info"
    low = "low"
    medium = "medium"
    high = "high"


class EvidenceClass(StrEnum):
    verified_intelligence = "verified_intelligence"
    direct_observation = "direct_observation"
    heuristic_indicator = "heuristic_indicator"
    unverified_information = "unverified_information"
    contradictory_evidence = "contradictory_evidence"


class FindingCategory(StrEnum):
    impersonation = "impersonation"
    urgency = "urgency"
    credential_request = "credential_request"
    payment_pressure = "payment_pressure"
    context = "context"
    url_structure = "url_structure"
    lookalike_domain = "lookalike_domain"
    homograph = "homograph"
    shortener = "shortener"
    reputation = "reputation"
    other = "other"


class ExplanationSource(StrEnum):
    deterministic = "deterministic"
    ai = "ai"


class AiStatus(StrEnum):
    not_requested = "not_requested"
    succeeded = "succeeded"
    failed = "failed"
    unconfigured = "unconfigured"
    timeout = "timeout"


class LessonStatus(StrEnum):
    not_started = "not_started"
    in_progress = "in_progress"
    completed = "completed"


class ReportStatus(StrEnum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"


class Freshness(StrEnum):
    fresh = "fresh"
    stale = "stale"
    unknown = "unknown"
