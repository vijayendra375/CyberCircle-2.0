"""Safety Assistant endpoints (feature 40) — CyberCircle Safety Assistant.

A user-initiated educational safety assistant that helps students understand
everyday digital-safety questions. Groq is optional; returns an honest
unavailable state when not configured.

Mounted under ``/safety-assistant`` per the Feature 40 API contract.
"""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth, get_db
from app.services.ai.assistant import build_assistant_explainer
from app.services.safety_assistant.schemas import (
    SafetyAssistantRequest,
    SafetyAssistantResponse,
)
from app.services.safety_assistant.service import SafetyAssistant

router = APIRouter(prefix="/safety-assistant", tags=["safety-assistant"])


def _get_explainer(request: Request):
    """Build the assistant provider client from server-side settings."""
    settings = request.app.state.settings
    return build_assistant_explainer(
        api_key=settings.groq_api_key,
        base_url=settings.groq_base_url,
        model=settings.groq_model,
        timeout_s=settings.groq_timeout_s,
        max_retries=settings.groq_max_retries,
    )


@router.post(
    "/ask",
    response_model=SafetyAssistantResponse,
)
def ask_safety_assistant(
    payload: SafetyAssistantRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
) -> SafetyAssistantResponse:
    """Feature 40: ask the safety assistant a digital-safety question.

    The assistant provides safe, concise, age-appropriate guidance and never
    alters scan scores, evidence, or classifications. Groq is optional;
    returns an honest unavailable state when not configured.

    Raw submitted messages, URLs, snippets, domains, passwords, or PII are
    never sent to the AI provider. Input is minimised before being passed to
    the provider.
    """
    explainer = _get_explainer(request)
    settings = request.app.state.settings
    assistant = SafetyAssistant(
        explainer,
        daily_limit=settings.ai_daily_request_limit,
        user_hourly_limit=settings.ai_user_hourly_limit,
    )
    result = assistant.answer(
        question=payload.question, topic=payload.topic, db=db, user_id=ctx.user.id
    )

    # Documented contract (feature 40): EVERY service status is a normal
    # 200 response carrying {answer, topic, status, message}. The status
    # field discriminates "ok" | "unavailable" | "error"; for
    # "unavailable"/"error" the message explains the situation honestly and
    # `answer` carries the deterministic general guidance (explicitly NOT
    # AI-generated). Mapping these to 503 error envelopes would discard the
    # guidance exactly when students need it and break the agreed schema.
    return SafetyAssistantResponse(
        answer=result.answer,
        topic=result.topic,
        status=result.status,
        message=result.message,
    )
