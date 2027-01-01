"""Data models for the detection engine.

These are pure data classes (no ORM) used internally by the detection engine
and converted to ORM models in the service layer.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class Finding:
    """A single detection finding with its metadata."""

    rule_id: str
    category: str  # FindingCategory value
    title: str
    description: str
    severity: str  # Severity value
    weight: int
    params: dict[str, Any] | None = None


@dataclass(slots=True)
class Evidence:
    """Evidence supporting a finding."""

    evidence_class: str  # EvidenceClass value
    source: str | None = None
    snippet: str | None = None
    notes: str | None = None
    # Link to finding by rule_id (set by engine)
    finding_rule_id: str | None = None


@dataclass(slots=True)
class RiskAssessment:
    """Overall risk assessment for a scan."""

    risk_score: int  # 0-100
    risk_level: str  # RiskLevel value
    confidence: float  # 0.0-1.0
    confidence_factors: dict[str, float]
    score_breakdown: dict[str, int]  # rule_id -> weight
    explanation_text: str
    explanation_source: str = "deterministic"  # ExplanationSource value
    ai_status: str = "not_requested"  # AiStatus value
    scoring_version: str = "1.3"
    ai_explanation_text: str | None = None


@dataclass(slots=True)
class DetectionResult:
    """Complete result of analyzing a message or URL."""

    kind: str  # "message" or "url"
    findings: list[Finding]
    evidences: list[Evidence]
    assessment: RiskAssessment
    # For message scans
    language: str | None = None
    char_count: int | None = None
    # For URL scans
    url_raw: str | None = None
    url_normalized: str | None = None
    domain: str | None = None
    domain_punycode: str | None = None
    is_punycode: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Serialize for debugging/logging."""
        return {
            "kind": self.kind,
            "findings": [
                {
                    "rule_id": f.rule_id,
                    "category": f.category,
                    "title": f.title,
                    "severity": f.severity,
                    "weight": f.weight,
                }
                for f in self.findings
            ],
            "risk_score": self.assessment.risk_score,
            "risk_level": self.assessment.risk_level,
            "confidence": self.assessment.confidence,
        }