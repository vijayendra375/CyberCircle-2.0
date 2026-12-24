"""Redacted prompt-context builder (feature 25, AGENTS.md §6 AI protections).

Security property: the AI provider receives ONLY engine-authored metadata
(rule ids, categories, titles, severities, weights, score/level/confidence).
The submitted message/URL text, evidence snippets (which quote user content),
domains, emails and any personal data are NEVER included — so prompt-
injection payloads inside user content cannot reach the model at all.
"""

from __future__ import annotations

from app.models.scan import Scan
from app.services.ai.schemas import AiContextFinding, AiExplanationContext


def build_explanation_context(scan: Scan) -> AiExplanationContext:
    """Build the strict, redacted context for one stored scan."""
    assessment = scan.assessment
    findings: list[AiContextFinding] = []
    contradicted = 0
    obfuscation = False

    for finding in scan.findings:
        params = finding.params or {}
        if params.get("contradicted_by_safety_context") is True:
            contradicted += 1
        if finding.rule_id.startswith("MSG.OBFUSCATION."):
            obfuscation = True
        findings.append(
            AiContextFinding(
                rule_id=finding.rule_id,
                category=finding.category.value,
                title=finding.title,
                severity=finding.severity.value,
                weight=finding.weight,
            )
        )

    if assessment is None:
        # Defensive: scans always have an assessment in this system, but the
        # context builder must never crash the explain flow.
        raise ValueError("Scan has no assessment; cannot build an explanation context.")

    return AiExplanationContext(
        scan_kind=scan.kind.value,
        risk_score=assessment.risk_score,
        risk_level=assessment.risk_level.value,
        confidence=assessment.confidence,
        scoring_version=assessment.scoring_version,
        findings=findings,
        contradicted_count=contradicted,
        obfuscation_detected=obfuscation,
    )