"""Scan schemas: creation requests, responses, and detail views.

English-only product (D-024): scan *inputs* accept English only. The stored
``Language`` enum and historical rows are retained unchanged; output/detail
schemas still expose the recorded language of existing scans.
"""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict
from pydantic.types import StringConstraints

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

# --- Creation requests ---

class MessageScanCreate(BaseModel):
    """Request to scan a message (English only)."""

    text: Annotated[str, StringConstraints(min_length=1, max_length=10000)]
    language: Literal["en"] = "en"
    ai_analysis_consent: bool = False

    model_config = ConfigDict(extra="forbid")


class UrlScanCreate(BaseModel):
    """Request to scan a URL."""

    url: Annotated[str, StringConstraints(min_length=1, max_length=2048)]
    ai_analysis_consent: bool = False
    # Note: HttpUrl would validate but we want to analyze *any* string as URL,
    # including suspicious ones. Validation happens in the detection engine.

    model_config = ConfigDict(extra="forbid")


class CompareMessagesRequest(BaseModel):
    """Request to compare two messages (English only)."""

    a: Annotated[str, StringConstraints(min_length=1, max_length=10000)]
    b: Annotated[str, StringConstraints(min_length=1, max_length=10000)]
    language: Literal["en"] = "en"

    model_config = ConfigDict(extra="forbid")


class CompareUrlsRequest(BaseModel):
    """Request to compare two URLs."""

    a: Annotated[str, StringConstraints(min_length=1, max_length=2048)]
    b: Annotated[str, StringConstraints(min_length=1, max_length=2048)]

    model_config = ConfigDict(extra="forbid")


# --- Response schemas ---

class ScanCreateResponse(BaseModel):
    """Response after creating a scan."""

    scan_id: int
    kind: ScanKind
    risk_score: int
    risk_level: RiskLevel
    confidence: float
    message: str

    model_config = ConfigDict(from_attributes=True)


# --- Detail schemas (Phase 1) ---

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
    # AI explanation cache (feature 25, D-026): stored separately so the
    # deterministic explanation_text is never overwritten.
    ai_explanation_text: str | None = None
    explanation_source: ExplanationSource
    ai_status: AiStatus
    scoring_version: str


class ExplainOut(BaseModel):
    """Response of POST /scans/{id}/explain (feature 25)."""

    scan_id: int
    # Deterministic explanation — always present, the record of authority.
    explanation: str
    # AI wording when available/successful; always labeled in the UI.
    ai_explanation: str | None = None
    ai_status: AiStatus
    # Honest human-readable status (unconfigured/failed/timeout/cached...).
    message: str


class RecommendationOut(BaseModel):
    """One deterministic safety recommendation (feature 26)."""

    category: str | None = None
    text: str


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
    # Computed (not stored) by the endpoint from the findings above.
    recommendations: list[RecommendationOut] = []


# --- Evidence graph (feature 21) ---

class GraphNodeOut(BaseModel):
    id: str
    type: str  # scan | assessment | finding | evidence | recommendation
    position: dict[str, float]
    data: dict[str, Any]


class GraphEdgeOut(BaseModel):
    id: str
    source: str
    target: str
    label: str | None = None


class ScanGraphOut(BaseModel):
    """React Flow-compatible graph built strictly from stored scan data."""

    nodes: list[GraphNodeOut]
    edges: list[GraphEdgeOut]
    truncated: bool = False


# --- Comparison response ---

class CompareFindingOut(BaseModel):
    """One detected indicator on a comparison side."""

    rule_id: str
    category: FindingCategory
    title: str
    severity: Severity
    weight: int


class CompareEvidenceOut(BaseModel):
    """One evidence snippet supporting a comparison-side finding."""

    finding_rule_id: str | None = None
    evidence_class: EvidenceClass
    source: str | None = None
    snippet: str | None = None
    notes: str | None = None


class CompareSide(BaseModel):
    """Full analysis of one comparison input (A or B)."""

    kind: ScanKind
    # Message side
    content: str | None = None
    language: Language | None = None
    char_count: int | None = None
    # URL side
    url_raw: str | None = None
    url_normalized: str | None = None
    domain: str | None = None
    is_punycode: bool = False
    # Assessment (risk and confidence stay separate)
    risk_score: int
    risk_level: RiskLevel
    confidence: float
    explanation: str
    findings: list[CompareFindingOut]
    evidences: list[CompareEvidenceOut]


class CompareIndicator(BaseModel):
    """A shared or differing indicator between the two sides."""

    rule_id: str
    title: str
    category: FindingCategory
    severity: Severity


class ComparisonDetail(BaseModel):
    """Detailed comparison result."""

    shared_indicators: list[CompareIndicator]
    only_in_a: list[CompareIndicator]
    only_in_b: list[CompareIndicator]
    score_a: int
    score_b: int
    level_a: RiskLevel
    level_b: RiskLevel


class CompareResponse(BaseModel):
    """Full comparison response (never persisted; returned to the caller only)."""

    a: CompareSide
    b: CompareSide
    comparison: ComparisonDetail