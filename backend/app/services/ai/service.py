"""Explanation orchestration (feature 25).

Order of operations (master directive §11 / FEATURE_SPECIFICATIONS 25-A1):
1. deterministic detection has already produced findings (at scan time);
2. evidence is stored and validated;
3. risk + confidence are already calculated and never touched here;
4. a structured, REDACTED context is built from stored findings;
5. Groq may generate a plain-language explanation (only when configured,
   enabled in privacy settings, and not already cached);
6. the output is strict-schema validated with a rule-id cross-check;
7. invalid/unavailable AI output falls back to the deterministic text —
   which is never overwritten (D-026: separate ``ai_explanation_text``
   column).

The AI can never change the risk score, evidence, findings or permissions;
it only adds labeled wording. Every call is audit-logged without secrets or
user content.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.models.enums import AiStatus
from app.models.scan import Scan
from app.models.user import User
from app.services.ai.context import build_explanation_context
from app.services.ai.groq import (
    STATUS_UNCONFIGURED,
    AiCallOutcome,
    AiExplanationFailed,
    AiExplanationOk,
    GroqExplainer,
)
from app.services.audit import record_audit


@dataclass(frozen=True, slots=True)
class ExplainResult:
    """What the API returns; the UI labels each part explicitly."""

    scan_id: int
    explanation: str  # deterministic text — the record of authority
    ai_explanation: str | None  # AI wording (labeled "AI-generated"), if any
    ai_status: AiStatus
    message: str  # honest human-readable status


def explain_scan(
    db: Session,
    scan: Scan,
    user: User,
    explainer: GroqExplainer,
    *,
    daily_limit: int | None = None,
    user_hourly_limit: int | None = None,
) -> ExplainResult:
    """Produce the explanation result for one scan (owner-only at API layer).

    ``daily_limit``/``user_hourly_limit`` override the AI reliability caps
    (H2) for this call; the endpoint passes them from server-side settings.
    """
    if daily_limit is None or user_hourly_limit is None:
        from app.core.config import get_settings

        _settings = get_settings()
        daily_limit = daily_limit if daily_limit is not None else _settings.ai_daily_request_limit
        user_hourly_limit = (
            user_hourly_limit
            if user_hourly_limit is not None
            else _settings.ai_user_hourly_limit
        )
    assessment = scan.assessment
    if assessment is None:  # defensive; scans always carry an assessment
        raise ValueError("Scan has no assessment; cannot explain.")

    deterministic = assessment.explanation_text
    from app.services.profile import ensure_privacy

    privacy = ensure_privacy(db, user)

    # 1. Privacy toggle OFF → deterministic only; no AI call is made.
    if not privacy.ai_explanations_enabled:
        return ExplainResult(
            scan_id=scan.id,
            explanation=deterministic,
            ai_explanation=assessment.ai_explanation_text,
            ai_status=AiStatus.not_requested,
            message=(
                "AI explanations are turned off in your Privacy settings; the "
                "deterministic explanation is the record."
            ),
        )

    # 2. Cache (quota-friendly): a previous successful AI text is reused,
    #    the provider is NOT called again.
    if (
        assessment.ai_status == AiStatus.succeeded
        and assessment.ai_explanation_text
    ):
        return ExplainResult(
            scan_id=scan.id,
            explanation=deterministic,
            ai_explanation=assessment.ai_explanation_text,
            ai_status=AiStatus.succeeded,
            message="Cached AI explanation (provider not called again).",
        )

    # 3. Unconfigured → honest state; deterministic text stands.
    if not explainer.is_configured:
        _record(db, scan, user, STATUS_UNCONFIGURED, detail=None, commit=True)
        return ExplainResult(
            scan_id=scan.id,
            explanation=deterministic,
            ai_explanation=None,
            ai_status=AiStatus.unconfigured,
            message=(
                "AI explanations are not configured for this deployment. The "
                "deterministic explanation above is unaffected."
            ),
        )

    # 4. Reliability guards (H2): the circuit breaker is process-local,
    # while production quota reservations are atomic and database-backed.
    from app.ai.reliability import get_breaker, get_caps

    breaker = get_breaker()
    if breaker.is_open:
        return ExplainResult(
            scan_id=scan.id,
            explanation=deterministic,
            ai_explanation=assessment.ai_explanation_text,
            ai_status=AiStatus.failed,
            message=(
                "AI explanations are temporarily paused (circuit breaker "
                "open after consecutive provider failures). The "
                "deterministic explanation is unaffected."
            ),
        )

    # Build the validated, redacted context before reserving quota so a local
    # context-validation failure does not consume a provider-call slot.
    try:
        context = build_explanation_context(scan)
    except ValueError as exc:
        return ExplainResult(
            scan_id=scan.id,
            explanation=deterministic,
            ai_explanation=None,
            ai_status=AiStatus.failed,
            message=f"Explanation context could not be built: {exc}",
        )

    persistent_quota = db.get_bind().dialect.name == "postgresql"
    if persistent_quota:
        from app.core.ratelimit import persistent_ai_quota_check

        daily_allowed, user_allowed = persistent_ai_quota_check(
            db, user.id, daily_limit, user_hourly_limit
        )
    else:
        caps = get_caps(daily_limit=daily_limit, user_hourly_limit=user_hourly_limit)
        daily_allowed = not caps.daily_exceeded
        user_allowed = not caps.user_hourly_exceeded_map(user.id)

    if not daily_allowed:
        return ExplainResult(
            scan_id=scan.id,
            explanation=deterministic,
            ai_explanation=assessment.ai_explanation_text,
            ai_status=AiStatus.failed,
            message=(
                "The daily AI explanation limit is reached. The "
                "deterministic explanation is unaffected; try again later."
            ),
        )
    if not user_allowed:
        return ExplainResult(
            scan_id=scan.id,
            explanation=deterministic,
            ai_explanation=assessment.ai_explanation_text,
            ai_status=AiStatus.failed,
            message=(
                "The hourly AI explanation limit for this account is "
                "reached. The deterministic explanation is unaffected."
            ),
        )

    # 5-7. Call, validate (client-side), persist or fall back.
    try:
        context = build_explanation_context(scan)
    except ValueError as exc:
        return ExplainResult(
            scan_id=scan.id,
            explanation=deterministic,
            ai_explanation=None,
            ai_status=AiStatus.failed,
            message=f"Explanation context could not be built: {exc}",
        )

    if not persistent_quota:
        caps.record_call(user.id)  # quota counts attempts sent to the provider
    outcome: AiCallOutcome = explainer.explain(context)

    if isinstance(outcome, AiExplanationOk):
        breaker.record_success()
        assessment.ai_explanation_text = outcome.text
        assessment.ai_status = AiStatus.succeeded
        _record(
            db,
            scan,
            user,
            AiStatus.succeeded.value,
            detail={"cited_rule_ids": outcome.cited_rule_ids},
        )
        db.commit()
        return ExplainResult(
            scan_id=scan.id,
            explanation=deterministic,
            ai_explanation=outcome.text,
            ai_status=AiStatus.succeeded,
            message="AI explanation generated (labeled; scores unchanged).",
        )

    failure: AiExplanationFailed = outcome
    breaker.record_failure()
    assessment.ai_status = AiStatus(failure.status)
    _record(db, scan, user, failure.status, detail={"reason": failure.message})
    db.commit()
    return ExplainResult(
        scan_id=scan.id,
        explanation=deterministic,
        ai_explanation=None,
        ai_status=AiStatus(failure.status),
        message=(
            f"The AI explanation is unavailable ({failure.message}). The "
            "deterministic explanation is unaffected."
        ),
    )


def _record(
    db: Session,
    scan: Scan,
    user: User,
    ai_status: str,
    *,
    detail: dict | None,
    commit: bool = False,
) -> None:
    """Audit the explain attempt without secrets or user content."""
    merged = {"scan_id": scan.id, "ai_status": ai_status}
    if detail:
        merged.update(detail)
    record_audit(
        db,
        "scan.explain",
        user_id=user.id,
        target_type="scan",
        target_id=scan.id,
        outcome="success" if ai_status == AiStatus.succeeded.value else "denied",
        detail=merged,
        commit=commit,
    )