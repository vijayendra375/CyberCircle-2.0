"""Scan endpoints: create message/URL scans, compare, detail, graph."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth, get_db
from app.core.errors import NotFoundError, ValidationFailed
from app.models.scan import Scan
from app.schemas.academy import LearnMappingOut
from app.schemas.scan import (
    CompareMessagesRequest,
    CompareResponse,
    CompareUrlsRequest,
    ExplainOut,
    MessageScanCreate,
    RecommendationOut,
    ScanCreateResponse,
    ScanDetailOut,
    ScanGraphOut,
    UrlScanCreate,
)
from app.services import academy as academy_service
from app.services.ai import build_explainer, explain_scan
from app.services.detection import analyze_message, analyze_url
from app.services.graph import build_scan_graph
from app.services.recommendations import Recommendation, recommendations_for
from app.services.scan import (
    compare_message_scans,
    compare_url_scans,
    create_message_scan,
    create_url_scan,
)

router = APIRouter(prefix="/scans", tags=["scans"])


def _owned_scan(scan_id: int, ctx: AuthContext, db: Session) -> Scan:
    """Owner-only scan lookup; 404 (never 403) to avoid an existence oracle."""
    scan = db.get(Scan, scan_id)
    if scan is None or scan.user_id != ctx.user.id:
        raise NotFoundError("Scan not found.")
    return scan


def _recommendations_for(scan: Scan) -> list[Recommendation]:
    """Deterministic recommendations derived from the scan's stored findings."""
    categories = [finding.category.value for finding in scan.findings]
    any_contradicted = any(
        (finding.params or {}).get("contradicted_by_safety_context") is True
        or (finding.severity.value == "info" and finding.weight == 0)
        for finding in scan.findings
    )
    return recommendations_for(categories, any_contradicted=any_contradicted)


# --- Public demo scans (no account, no persistence) ---

def _demo_result_payload(result) -> dict:
    """Return only safe, non-identifying result metadata for public demo scans.

    Submitted text, URL query strings, evidence snippets, and extracted
    parameters are deliberately excluded from the response and database.
    """
    return {
        "kind": result.kind,
        "risk_score": result.assessment.risk_score,
        "risk_level": result.assessment.risk_level,
        "confidence": result.assessment.confidence,
        "explanation": result.assessment.explanation_text,
        "ai_explanation": result.assessment.ai_explanation_text,
        "ai_status": result.assessment.ai_status,
        "findings": [
            {
                "rule_id": finding.rule_id,
                "category": finding.category,
                "title": finding.title,
                "description": finding.description,
                "severity": finding.severity,
                "weight": finding.weight,
            }
            for finding in result.findings
        ],
    }


@router.post("/demo/message")
def demo_message_scan(payload: MessageScanCreate, db: Session = Depends(get_db)) -> dict:
    """Run a no-login, non-persistent message scan; middleware rate-limits it."""
    try:
        result = analyze_message(payload.text, payload.language)
        if payload.ai_analysis_consent:
            from app.services.scan import _apply_groq_second_opinion
            result = _apply_groq_second_opinion(result, "message", payload.text, db)
            # Demo scans are not persisted, but their shared AI quota reservation
            # must survive request teardown and be visible across instances.
            db.commit()
        return _demo_result_payload(result)
    except ValueError as exc:
        raise ValidationFailed(str(exc)) from exc


@router.post("/demo/url")
def demo_url_scan(payload: UrlScanCreate, db: Session = Depends(get_db)) -> dict:
    """Run a no-login, non-persistent URL-string scan; never fetches the URL."""
    try:
        result = analyze_url(payload.url)
        if payload.ai_analysis_consent:
            from app.services.scan import _apply_groq_second_opinion
            result = _apply_groq_second_opinion(result, "url", payload.url, db)
            # Demo scans are not persisted, but their shared AI quota reservation
            # must survive request teardown and be visible across instances.
            db.commit()
        return _demo_result_payload(result)
    except ValueError as exc:
        raise ValidationFailed(str(exc)) from exc


# --- Scan creation ---

@router.post("/message", response_model=ScanCreateResponse, status_code=201)
def create_message_scan_endpoint(
    payload: MessageScanCreate,
    request: Request,
    ctx: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
) -> ScanCreateResponse:
    """Analyze a message for safety indicators and persist the scan.

    - Validates text length (1-10,000 chars); English-only input (D-024).
    - Runs deterministic detection engine.
    - Persists scan, findings, evidence, and risk assessment.
    - Returns scan ID and summary for redirect to detail view.
    """
    scan = create_message_scan(
        db=db,
        user_id=ctx.user.id,
        text=payload.text,
        language=payload.language,
        ai_analysis_consent=payload.ai_analysis_consent,
    )
    return ScanCreateResponse(
        scan_id=scan.id,
        kind=scan.kind,
        risk_score=scan.assessment.risk_score,
        risk_level=scan.assessment.risk_level,
        confidence=scan.assessment.confidence,
        message="Message scan completed.",
    )


@router.post("/url", response_model=ScanCreateResponse, status_code=201)
def create_url_scan_endpoint(
    payload: UrlScanCreate,
    request: Request,
    ctx: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
) -> ScanCreateResponse:
    """Analyze a URL for safety indicators and persist the scan.

    - Validates URL string length (1-2,048 chars).
    - Runs deterministic detection engine (URL string only — never fetched).
    - Persists scan, findings, evidence, and risk assessment.
    - Returns scan ID and summary for redirect to detail view.
    """
    scan = create_url_scan(
        db=db,
        user_id=ctx.user.id,
        url=payload.url,
        ai_analysis_consent=payload.ai_analysis_consent,
    )
    return ScanCreateResponse(
        scan_id=scan.id,
        kind=scan.kind,
        risk_score=scan.assessment.risk_score,
        risk_level=scan.assessment.risk_level,
        confidence=scan.assessment.confidence,
        message="URL scan completed.",
    )


# --- Scan detail (Phase 1) + recommendations (feature 26) ---

@router.get("/{scan_id}", response_model=ScanDetailOut)
def scan_detail(
    scan_id: int,
    ctx: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
) -> ScanDetailOut:
    """Get full scan detail with deterministic recommendations (owner-only)."""
    scan = _owned_scan(scan_id, ctx, db)
    out = ScanDetailOut.model_validate(scan)
    out.recommendations = [
        RecommendationOut(category=rec.category, text=rec.text)
        for rec in _recommendations_for(scan)
    ]
    return out


# --- AI explanation (feature 25; Groq-only, deterministic fallback) ---

@router.post("/{scan_id}/explain", response_model=ExplainOut)
def explain_scan_endpoint(
    scan_id: int,
    request: Request,
    ctx: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
) -> ExplainOut:
    """Generate (or return the cached) AI explanation for a scan (owner-only).

    Guarantees:
    - the deterministic explanation is ALWAYS returned and never altered;
    - Groq is called only when configured AND enabled in privacy settings
      AND not already cached (quota-friendly);
    - AI output is strict-schema validated with a rule-id cross-check; any
      invalid/unavailable output falls back to the deterministic text with an
      honest ``ai_status``;
    - the AI can never change scores, evidence, findings or permissions.
    """
    scan = _owned_scan(scan_id, ctx, db)
    settings = request.app.state.settings
    explainer = build_explainer(
        api_key=settings.groq_api_key,
        base_url=settings.groq_base_url,
        model=settings.groq_model,
        timeout_s=settings.groq_timeout_s,
        max_retries=settings.groq_max_retries,
    )
    result = explain_scan(
        db,
        scan,
        ctx.user,
        explainer,
        daily_limit=settings.ai_daily_request_limit,
        user_hourly_limit=settings.ai_user_hourly_limit,
    )
    return ExplainOut(
        scan_id=result.scan_id,
        explanation=result.explanation,
        ai_explanation=result.ai_explanation,
        ai_status=result.ai_status,
        message=result.message,
    )


# --- Evidence graph (feature 21) ---

@router.get("/{scan_id}/graph", response_model=ScanGraphOut)
def scan_graph(
    scan_id: int,
    ctx: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
) -> ScanGraphOut:
    """React Flow graph built strictly from stored scan data (owner-only).

    Nodes: submitted content, assessment (score/level/confidence separate),
    findings, their evidence, and deterministic recommendations. Every edge
    mirrors a real stored relationship. A zero-finding scan still renders an
    honest scan+assessment graph (feature 21-A3) — never an error.
    """
    scan = _owned_scan(scan_id, ctx, db)
    graph = build_scan_graph(db, scan, _recommendations_for(scan))
    return ScanGraphOut(**graph)


# --- Scan-to-Learning (feature 28) ---

@router.get("/{scan_id}/learn", response_model=LearnMappingOut)
def scan_learn(
    scan_id: int,
    ctx: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
) -> LearnMappingOut:
    """Map this scan's finding categories to recommended lessons + quiz
    topics (owner-only). A scan with no findings gets the general-safety
    lesson; the mapping table covers every finding category."""
    scan = _owned_scan(scan_id, ctx, db)
    categories = [finding.category.value for finding in scan.findings]
    mapping = academy_service.learn_mapping(db, ctx.user, categories)
    return LearnMappingOut(scan_id=scan_id, **mapping)


# --- Comparison ---

@router.post("/compare/messages", response_model=CompareResponse)
def compare_messages_endpoint(
    payload: CompareMessagesRequest,
    ctx: AuthContext = Depends(get_auth),
) -> CompareResponse:
    """Compare two messages side-by-side (no persistence; English-only)."""
    result = compare_message_scans(payload.a, payload.b, payload.language)
    return CompareResponse(
        a=result["a"],
        b=result["b"],
        comparison=result["comparison"],
    )


@router.post("/compare/urls", response_model=CompareResponse)
def compare_urls_endpoint(
    payload: CompareUrlsRequest,
    ctx: AuthContext = Depends(get_auth),
) -> CompareResponse:
    """Compare two URLs side-by-side (no persistence)."""
    result = compare_url_scans(payload.a, payload.b)
    return CompareResponse(
        a=result["a"],
        b=result["b"],
        comparison=result["comparison"],
    )