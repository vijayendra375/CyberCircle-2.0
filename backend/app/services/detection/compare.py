"""Comparison engine for side-by-side scan analysis.

Pure functions: run the same deterministic message/URL engines on both inputs
and report shared vs differing indicators. Comparison never persists scans and
never mutates stored data.
"""

from __future__ import annotations

from typing import Any

from app.services.detection.message import analyze_message
from app.services.detection.models import DetectionResult
from app.services.detection.url import analyze_url


def _side_payload(result: DetectionResult) -> dict[str, Any]:
    """Serialize one side of a comparison for the API response.

    Includes findings, evidence snippets, the assessment (risk and confidence
    are separate fields) and the submitted content/URL for display. Content is
    returned only to the requesting user; nothing is persisted.
    """
    payload: dict[str, Any] = {
        "kind": result.kind,
        "risk_score": result.assessment.risk_score,
        "risk_level": result.assessment.risk_level,
        "confidence": result.assessment.confidence,
        "explanation": result.assessment.explanation_text,
        "findings": [
            {
                "rule_id": f.rule_id,
                "category": f.category,
                "title": f.title,
                "severity": f.severity,
                "weight": f.weight,
            }
            for f in result.findings
        ],
        "evidences": [
            {
                "finding_rule_id": e.finding_rule_id,
                "evidence_class": e.evidence_class,
                "source": e.source,
                "snippet": e.snippet,
                "notes": e.notes,
            }
            for e in result.evidences
        ],
    }
    if result.kind == "message":
        payload["language"] = result.language
        payload["char_count"] = result.char_count
    else:
        payload["url_raw"] = result.url_raw
        payload["url_normalized"] = result.url_normalized
        payload["domain"] = result.domain
        payload["is_punycode"] = result.is_punycode
    return payload


def _comparison_block(
    result_a: DetectionResult, result_b: DetectionResult
) -> dict[str, Any]:
    """Shared/differing indicator sets plus per-side scores."""
    rules_a = {f.rule_id for f in result_a.findings}
    rules_b = {f.rule_id for f in result_b.findings}
    shared = rules_a & rules_b
    only_a = rules_a - rules_b
    only_b = rules_b - rules_a

    findings_a = {f.rule_id: f for f in result_a.findings}
    findings_b = {f.rule_id: f for f in result_b.findings}

    def indicators(rule_ids: set[str], source: dict[str, Any]) -> list[dict[str, str]]:
        return [
            {
                "rule_id": rule_id,
                "title": source[rule_id].title,
                "category": source[rule_id].category,
                "severity": source[rule_id].severity,
            }
            for rule_id in sorted(rule_ids)
        ]

    return {
        "shared_indicators": indicators(shared, findings_a),
        "only_in_a": indicators(only_a, findings_a),
        "only_in_b": indicators(only_b, findings_b),
        "score_a": result_a.assessment.risk_score,
        "score_b": result_b.assessment.risk_score,
        "level_a": result_a.assessment.risk_level,
        "level_b": result_b.assessment.risk_level,
    }


def compare_messages(text_a: str, text_b: str, language: str = "en") -> dict:
    """Compare two messages side by side (no persistence)."""
    result_a = analyze_message(text_a, language)
    result_b = analyze_message(text_b, language)

    payload_a = _side_payload(result_a)
    payload_b = _side_payload(result_b)
    payload_a["content"] = text_a.strip()
    payload_b["content"] = text_b.strip()

    return {
        "a": payload_a,
        "b": payload_b,
        "comparison": _comparison_block(result_a, result_b),
    }


def compare_urls(url_a: str, url_b: str) -> dict:
    """Compare two URLs side by side (no persistence, never fetched)."""
    result_a = analyze_url(url_a)
    result_b = analyze_url(url_b)
    return {
        "a": _side_payload(result_a),
        "b": _side_payload(result_b),
        "comparison": _comparison_block(result_a, result_b),
    }