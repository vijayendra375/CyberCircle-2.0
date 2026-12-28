"""Scan service: integrates detection engine with database persistence."""

from __future__ import annotations

import hashlib
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ValidationFailed
from app.models.enums import (
    EvidenceClass,
    ExplanationSource,
    FindingCategory,
    Language,
    RiskLevel,
    Severity,
)
from app.models.scan import (
    Evidence,
    Finding,
    MessageScan,
    RiskAssessment,
    Scan,
    ScanKind,
    ScanStatus,
    UrlScan,
)
from app.services.detection import (
    DetectionResult,
    analyze_message,
    analyze_url,
    compare_messages,
    compare_urls,
)
from app.services.reputation import (
    ReputationUnavailable,
    get_reputation_provider,
)


def _run_message(text: str, language: str) -> DetectionResult:
    """Run the message engine, mapping input problems to the 422 envelope."""
    if language != "en":
        raise ValidationFailed(
            "CyberCircle 2.0 analyzes English messages only.",
            details=[{
                "field": "language",
                "issue": "Only 'en' is supported (English-only product).",
            }],
        )
    try:
        return analyze_message(text, language)
    except ValueError as exc:
        raise ValidationFailed(
            str(exc), details=[{"field": "text", "issue": str(exc)}]
        ) from exc


def _run_url(url: str) -> DetectionResult:
    """Run the URL engine, mapping input problems to the 422 envelope."""
    try:
        return analyze_url(url)
    except ValueError as exc:
        raise ValidationFailed(
            str(exc), details=[{"field": "url", "issue": str(exc)}]
        ) from exc


def _run_compare_messages(text_a: str, text_b: str, language: str) -> dict:
    if language != "en":
        raise ValidationFailed(
            "CyberCircle 2.0 analyzes English messages only.",
            details=[{
                "field": "language",
                "issue": "Only 'en' is supported (English-only product).",
            }],
        )
    try:
        return compare_messages(text_a, text_b, language)
    except ValueError as exc:
        raise ValidationFailed(
            str(exc),
            details=[
                {"field": "a", "issue": str(exc)},
                {"field": "b", "issue": str(exc)},
            ],
        ) from exc


def _run_compare_urls(url_a: str, url_b: str) -> dict:
    try:
        return compare_urls(url_a, url_b)
    except ValueError as exc:
        raise ValidationFailed(
            str(exc),
            details=[
                {"field": "a", "issue": str(exc)},
                {"field": "b", "issue": str(exc)},
            ],
        ) from exc


def _content_hash(text: str) -> str:
    """SHA-256 hash of content for deduplication."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _url_hash(url: str) -> str:
    """SHA-256 hash of normalized URL for deduplication."""
    return hashlib.sha256(url.encode("utf-8")).hexdigest()


def create_message_scan(
    db: Session,
    user_id: int,
    text: str,
    language: str,
    ai_analysis_consent: bool = False,
) -> Scan:
    """Create a new message scan from text analysis."""
    # Run detection (input problems raise ValidationFailed → 422 envelope)
    result = _run_message(text, language)
    if ai_analysis_consent:
        result = _apply_groq_second_opinion(result, "message", text, db, user_id)

    # Create scan record
    scan = Scan(
        user_id=user_id,
        kind=ScanKind.message,
        status=ScanStatus.completed,
    )
    db.add(scan)
    db.flush()

    # Message scan payload
    msg_scan = MessageScan(
        scan_id=scan.id,
        language=Language(language),
        content=text.strip(),
        content_hash=_content_hash(text.strip()),
        char_count=result.char_count or len(text.strip()),
    )
    db.add(msg_scan)

    # Persist findings
    _persist_findings(db, scan.id, result)

    # Persist evidences
    _persist_evidences(db, scan.id, result)

    # Persist assessment
    _persist_assessment(db, scan.id, result)

    db.commit()
    db.refresh(scan)
    return scan


def create_url_scan(
    db: Session,
    user_id: int,
    url: str,
    ai_analysis_consent: bool = False,
) -> Scan:
    """Create a new URL scan from URL analysis."""
    # Run detection (input problems raise ValidationFailed → 422 envelope)
    result = _run_url(url)
    if ai_analysis_consent:
        result = _apply_groq_second_opinion(result, "url", url, db, user_id)

    # Create scan record
    scan = Scan(
        user_id=user_id,
        kind=ScanKind.url,
        status=ScanStatus.completed,
    )
    db.add(scan)
    db.flush()

    # URL scan payload
    url_scan = UrlScan(
        scan_id=scan.id,
        url_raw=url.strip(),
        url_normalized=result.url_normalized or url.strip(),
        url_hash=_url_hash(result.url_normalized or url.strip()),
        domain=result.domain or "",
        domain_punycode=result.domain_punycode,
        is_punycode=result.is_punycode,
    )
    db.add(url_scan)

    # Persist findings
    _persist_findings(db, scan.id, result)

    # Persist evidences
    _persist_evidences(db, scan.id, result)

    # Persist assessment
    _persist_assessment(db, scan.id, result)

    db.commit()
    db.refresh(scan)
    return scan



def _apply_groq_second_opinion(result: DetectionResult, kind: str, content: str, db: Session, user_id: int | None = None) -> DetectionResult:
    """Apply an explicitly consented Groq second opinion before persistence."""
    from app.core.config import get_settings
    from app.services.ai.classifier import GroqClassifier, fuse_risk_scores
    from app.core.ratelimit import persistent_hit
    from app.ai.reliability import get_breaker

    settings = get_settings()
    classifier = GroqClassifier(
        api_key=settings.groq_api_key,
        base_url=settings.groq_base_url,
        model=settings.groq_classification_model,
        timeout_s=settings.groq_timeout_s,
    )
    assessment = result.assessment
    if not classifier.is_configured:
        assessment.ai_status = "unconfigured"
        return result
    breaker = get_breaker()
    if breaker.is_open:
        assessment.ai_status = "failed"
        assessment.ai_explanation_text = "AI review is temporarily paused. The deterministic assessment remains authoritative."
        return result
    # Reserve shared organization-level quotas in the database before calling
    # Groq. A savepoint makes the three counters all-or-nothing on denial.
    quota = db.begin_nested()
    try:
        minute_ok, _ = persistent_hit(
            db, "ai:minute", settings.ai_classification_minute_limit, 60
        )
        daily_ok, _ = persistent_hit(
            db, "ai:daily", settings.ai_daily_request_limit, 86400
        )
        user_ok = True
        if user_id is not None:
            user_ok, _ = persistent_hit(
                db, f"ai:user:{user_id}",
                settings.ai_user_hourly_limit, 3600
            )
        if not (minute_ok and daily_ok and user_ok):
            quota.rollback()
            assessment.ai_status = "failed"
            assessment.ai_explanation_text = (
                "AI review was skipped because the service usage limit was reached. "
                "The deterministic assessment remains authoritative."
            )
            return result
        quota.commit()
    except Exception:
        quota.rollback()
        raise

    pipeline_context = {
        "risk_score": assessment.risk_score,
        "risk_level": assessment.risk_level,
        "confidence_estimate": assessment.confidence,
        "findings": [
            {
                "rule_id": finding.rule_id,
                "category": finding.category,
                "title": finding.title,
                "severity": finding.severity,
                "weight": finding.weight,
                "description": finding.description[:240],
            }
            for finding in result.findings[:20]
        ],
        "evidence_count": len(result.evidences),
    }
    model_result = classifier.analyze(kind, content, pipeline_context)
    if model_result is None:
        breaker.record_failure()
        assessment.ai_status = "failed"
        return result
    breaker.record_success()

    deterministic_score = assessment.risk_score
    fused_score = fuse_risk_scores(deterministic_score, model_result.risk_score)
    assessment.risk_score = fused_score
    assessment.risk_level = (
        "critical" if fused_score >= 75 else
        "high" if fused_score >= 50 else
        "medium" if fused_score >= 25 else "low"
    )
    assessment.confidence_factors = {
        **(assessment.confidence_factors or {}),
        "groq_model_estimated_confidence": model_result.confidence,
        "groq_second_opinion_used": 1.0,
    }
    indicator_text = "; ".join(model_result.indicators) or "No additional indicators returned."
    assessment.ai_explanation_text = f"{model_result.explanation}\n\nAI-identified indicators: {indicator_text}"
    assessment.ai_status = "succeeded"
    assessment.explanation_source = "ai"
    assessment.scoring_version = f"{assessment.scoring_version}+groq1"
    assessment.score_breakdown = {
        **(assessment.score_breakdown or {}),
        "GROQ.SECOND_OPINION": max(0, fused_score - deterministic_score),
    }
    return result


def _persist_findings(db: Session, scan_id: int, result: DetectionResult) -> None:
    """Persist findings from detection result."""
    for f in result.findings:
        finding = Finding(
            scan_id=scan_id,
            rule_id=f.rule_id,
            category=FindingCategory(f.category),
            title=f.title,
            description=f.description,
            severity=Severity(f.severity),
            weight=f.weight,
            params=f.params,
        )
        db.add(finding)
    db.flush()


def _persist_evidences(db: Session, scan_id: int, result: DetectionResult) -> None:
    """Persist evidences from detection result, linking to findings."""
    # Build rule_id -> finding_id map
    finding_map = {}
    for finding in db.execute(
        select(Finding).where(Finding.scan_id == scan_id)
    ).scalars():
        finding_map[finding.rule_id] = finding.id

    for ev in result.evidences:
        finding_id = finding_map.get(ev.finding_rule_id)
        evidence = Evidence(
            scan_id=scan_id,
            finding_id=finding_id,
            evidence_class=EvidenceClass(ev.evidence_class),
            source=ev.source,
            snippet=ev.snippet,
            notes=ev.notes,
        )
        db.add(evidence)
    db.flush()


def _persist_assessment(db: Session, scan_id: int, result: DetectionResult) -> None:
    """Persist risk assessment from detection result."""
    a = result.assessment
    assessment = RiskAssessment(
        scan_id=scan_id,
        risk_score=a.risk_score,
        risk_level=RiskLevel(a.risk_level),
        confidence=a.confidence,
        confidence_factors=a.confidence_factors,
        score_breakdown=a.score_breakdown,
        explanation_text=a.explanation_text,
        ai_explanation_text=a.ai_explanation_text,
        explanation_source=ExplanationSource(a.explanation_source),
        ai_status=a.ai_status,
        scoring_version=a.scoring_version,
    )
    db.add(assessment)
    db.flush()


# --------------------------------------------------------------------------- #
# Comparison service
# --------------------------------------------------------------------------- #

def compare_message_scans(text_a: str, text_b: str, language: str = "en") -> dict:
    """Compare two messages without persisting."""
    return _run_compare_messages(text_a, text_b, language)


def compare_url_scans(url_a: str, url_b: str) -> dict:
    """Compare two URLs without persisting."""
    return _run_compare_urls(url_a, url_b)


# --------------------------------------------------------------------------- #
# Reputation lookup (feature 19, D-008)
# --------------------------------------------------------------------------- #

def lookup_reputation(domain: str) -> dict[str, Any]:
    """Metadata-only domain reputation lookup through the provider interface.

    Never fetches the submitted URL's page content. With no provider
    configured (the Phase 2 default) this returns an explicit unavailable
    result — never fabricated reputation data (feature 19-A2/A3).
    """
    result = get_reputation_provider().lookup(domain)
    if isinstance(result, ReputationUnavailable):
        return {
            "available": False,
            "source": "none",
            "retrieved_at": result.retrieved_at,
            "message": result.reason,
        }
    return {
        "available": True,
        "source": result.source,
        "retrieved_at": result.retrieved_at,
        "data": result.data,
    }