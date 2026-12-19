"""Read-only scan detail schemas (used by the activity timeline in Phase 1)."""

from pydantic import BaseModel, ConfigDict

from app.models.enums import (
    AiStatus,
    EvidenceClass,
    ExplanationSource,
    FindingCategory,
    Language,
    RiskLevel,
    ScanKind,
    ScanStatus,
    Severity,
)
from app.schemas.common import UtcDateTime


class MessageScanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    language: Language
    content: str
    char_count: int


class UrlScanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    url_raw: str
    url_normalized: str
    domain: str
    domain_punycode: str | None = None
    is_punycode: bool


class FindingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    rule_id: str
    category: FindingCategory
    title: str
    description: str
    severity: Severity
    weight: int
    params: dict | None = None


class EvidenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    finding_id: int | None = None
    evidence_class: EvidenceClass
    source: str | None = None
    snippet: str | None = None
    notes: str | None = None


class AssessmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    risk_score: int
    risk_level: RiskLevel
    confidence: float
    confidence_factors: dict | None = None
    score_breakdown: dict | None = None
    explanation_text: str
    explanation_source: ExplanationSource
    ai_status: AiStatus
    scoring_version: str


class ScanDetailOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: ScanKind
    status: ScanStatus
    created_at: UtcDateTime
    message_scan: MessageScanOut | None = None
    url_scan: UrlScanOut | None = None
    findings: list[FindingOut]
    evidences: list[EvidenceOut]
    assessment: AssessmentOut | None = None
