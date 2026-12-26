"""Evidence graph builder (feature 21).

Builds React Flow-compatible nodes/edges STRICTLY from stored scan data:
the submitted content (scan), its findings, their evidence, the risk
assessment (score/level/confidence) and the deterministic recommendations.
No node or edge is decorative or fabricated — every relationship mirrors a
real foreign-key link in the database (scan→finding, finding→evidence,
scan→assessment).

Layout is deterministic (hierarchical rows, centered columns) so tests can
assert exact positions and the UI renders identically per scan.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.models.enums import ScanKind
from app.models.scan import Scan
from app.services.recommendations import Recommendation

# Layout constants (deterministic).
_ROW_HEIGHT = 150.0
_COLUMN_WIDTH = 240.0
_EVIDENCE_COLUMN_WIDTH = 200.0


def _excerpt(scan: Scan, limit: int = 90) -> str:
    """Short, safe label text for the scan node."""
    if scan.kind == ScanKind.message and scan.message_scan is not None:
        content = " ".join(scan.message_scan.content.split())
        return content[: limit - 1] + "…" if len(content) > limit else content
    if scan.kind == ScanKind.url and scan.url_scan is not None:
        return scan.url_scan.url_raw[: limit - 1] + "…" if len(scan.url_scan.url_raw) > limit else scan.url_scan.url_raw
    return f"Scan #{scan.id}"


def build_scan_graph(
    db: Session,
    scan: Scan,
    recommendations: list[Recommendation],
) -> dict[str, Any]:
    """Return {nodes, edges, truncated} for one scan (React Flow format).

    Node types: scan | assessment | finding | evidence | recommendation |
    limitation. Edges: scan→assessment ("scored by"), scan→finding
    ("triggered"), finding→evidence ("supports"), scan→recommendation
    ("advised"), scan→limitation ("limited by").
    """
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []

    # --- Row 0: the submitted content (scan) ---
    scan_id = f"scan-{scan.id}"
    nodes.append({
        "id": scan_id,
        "type": "scan",
        "position": {"x": 0.0, "y": 0.0},
        "data": {
            "label": f"Scan #{scan.id}",
            "kind": scan.kind.value,
            "excerpt": _excerpt(scan),
            "created_at": scan.created_at.isoformat() if scan.created_at else None,
        },
    })

    # --- Row 1: the risk assessment (score/level/confidence kept separate) ---
    assessment_row = 1
    if scan.assessment is not None:
        a = scan.assessment
        nodes.append({
            "id": f"assessment-{scan.id}",
            "type": "assessment",
            "position": {"x": 0.0, "y": _ROW_HEIGHT * assessment_row},
            "data": {
                "label": f"Risk {a.risk_score}/100 · {a.risk_level.value}",
                "risk_score": a.risk_score,
                "risk_level": a.risk_level.value,
                "confidence": a.confidence,
                "scoring_version": a.scoring_version,
            },
        })
        edges.append({
            "id": f"e-scored-{scan.id}",
            "source": scan_id,
            "target": f"assessment-{scan.id}",
            "label": "scored by",
        })

    # --- Row 2+: findings, then their evidence ---
    findings = sorted(scan.findings, key=lambda f: f.id)
    row = assessment_row + 1
    n = len(findings)
    for i, finding in enumerate(findings):
        x = (i - (n - 1) / 2) * _COLUMN_WIDTH
        nodes.append({
            "id": f"finding-{finding.id}",
            "type": "finding",
            "position": {"x": x, "y": _ROW_HEIGHT * row},
            "data": {
                "label": finding.title,
                "rule_id": finding.rule_id,
                "category": finding.category.value,
                "severity": finding.severity.value,
                "weight": finding.weight,
            },
        })
        edges.append({
            "id": f"e-triggered-{finding.id}",
            "source": scan_id,
            "target": f"finding-{finding.id}",
            "label": "triggered",
        })

        # Evidence rows under each finding.
        evidences = sorted(finding.evidences, key=lambda e: e.id)
        for j, ev in enumerate(evidences):
            ex = x + (j - (len(evidences) - 1) / 2) * _EVIDENCE_COLUMN_WIDTH
            nodes.append({
                "id": f"evidence-{ev.id}",
                "type": "evidence",
                "position": {"x": ex, "y": _ROW_HEIGHT * (row + 1)},
                "data": {
                    "label": (ev.snippet or ev.evidence_class.value)[:70],
                    "evidence_class": ev.evidence_class.value,
                    "source": ev.source,
                    "notes": ev.notes,
                },
            })
            edges.append({
                "id": f"e-supports-{ev.id}",
                "source": f"finding-{finding.id}",
                "target": f"evidence-{ev.id}",
                "label": "supports",
            })

    # --- Limitation nodes: honest coverage gaps derived from stored data ---
    # Never invented: each limitation reflects a real, persisted fact about
    # what these checks did and did not cover (feature 21 spec).
    limitations: list[tuple[str, str]] = []
    if scan.assessment is not None and scan.assessment.confidence_factors:
        factors = scan.assessment.confidence_factors
        if factors.get("reputation_unavailable"):
            limitations.append((
                f"limitation-reputation-{scan.id}",
                "Reputation not checked (no provider configured)",
            ))
    if any(
        (f.params or {}).get("contradicted_by_safety_context") is True
        for f in scan.findings
    ):
        limitations.append((
            f"limitation-contradicted-{scan.id}",
            "Some matches were downgraded by safety context",
        ))
    # Universal, always-true boundary disclosure for every scan.
    limitations.append((
        f"limitation-deterministic-{scan.id}",
        "Deterministic rule checks only — no finding is a guarantee of safety",
    ))
    lim_row = (row + 3) if recommendations else (row + 2)
    for i, (node_id, label) in enumerate(limitations):
        lx = (i - (len(limitations) - 1) / 2) * _COLUMN_WIDTH
        nodes.append({
            "id": node_id,
            "type": "limitation",
            "position": {"x": lx, "y": _ROW_HEIGHT * lim_row},
            "data": {"label": label, "kind": "limitation"},
        })
        edges.append({
            "id": f"e-limited-{scan.id}-{i}",
            "source": scan_id,
            "target": node_id,
            "label": "limited by",
        })

    # --- Last row: deterministic recommendations ---
    if recommendations:
        rec_row = row + 2
        m = len(recommendations)
        for k, rec in enumerate(recommendations):
            rx = (k - (m - 1) / 2) * _COLUMN_WIDTH
            nodes.append({
                "id": f"recommendation-{scan.id}-{k}",
                "type": "recommendation",
                "position": {"x": rx, "y": _ROW_HEIGHT * rec_row},
                "data": {
                    "label": rec.category or "General",
                    "category": rec.category,
                    "text": rec.text,
                },
            })
            edges.append({
                "id": f"e-advised-{scan.id}-{k}",
                "source": scan_id,
                "target": f"recommendation-{scan.id}-{k}",
                "label": "advised",
            })

    return {"nodes": nodes, "edges": edges, "truncated": False}