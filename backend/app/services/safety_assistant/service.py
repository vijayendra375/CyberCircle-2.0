"""CyberCircle Safety Assistant service — Feature 40 core logic.

Provides the SafetyAssistant class that answers user questions about digital
safety using the optional Groq provider with strict fail-closed behaviour.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.services.ai.assistant import AssistantExplainer
from app.services.ai.groq import (
    AiCallOutcome,
    AiExplanationFailed,
    AiExplanationOk,
)
from app.services.safety_assistant.topics import validate_topic
from app.services.safety_assistant.utils import build_redacted_context

# Maximum characters for the assistant's response.
MAX_RESPONSE_CHARS = 1200


@dataclass(frozen=True, slots=True)
class SafetyAssistantResult:
    """Outcome of a safety-assistant request."""

    answer: str
    topic: str | None
    status: str  # "ok" | "unavailable" | "error"
    message: str


class SafetyAssistant:
    """Feature 40 safety-assistant service.

    Answers user questions about digital safety using the optional Groq
    provider. Never sends raw user content to Groq — builds a redacted
    context from engine-authored metadata only. Returns an honest unavailable
    state when the provider is not configured or fails.
    """

    def __init__(
        self,
        explainer: AssistantExplainer | None,
        *,
        daily_limit: int | None = None,
        user_hourly_limit: int | None = None,
    ) -> None:
        self._explainer = explainer
        self._daily_limit = daily_limit
        self._user_hourly_limit = user_hourly_limit

    def answer(
        self,
        *,
        question: str,
        topic: str | None,
        db: Session | None = None,
        user_id: int = 0,
    ) -> SafetyAssistantResult:
        """Produce a safety-assistant answer for the given question."""
        if not question or not question.strip():
            return SafetyAssistantResult(
                answer="",
                topic=topic,
                status="error",
                message="Please ask a question.",
            )

        # Length contract: the request schema enforces 1-1000 characters
        # (SafetyAssistantRequest). The provider-context cap is a separate
        # input-minimisation detail - build_redacted_context truncates the
        # question to MAX_CONTEXT_QUESTION_CHARS - so no second, stricter
        # user-facing limit is applied here. (Step-2 fix: an earlier check
        # rejected schema-valid 501-1000 char questions with a misleading
        # "under 1,000 characters" message and no guidance.)

        topic_key = validate_topic(topic) if topic else None

        # Build a redacted context — no raw user content, URLs, or PII.
        context = build_redacted_context(question=question, topic=topic_key)

        # If Groq is not configured, return honest unavailable state.
        if self._explainer is None or not self._explainer.is_configured:
            return SafetyAssistantResult(
                answer=self._deterministic_fallback(topic_key),
                topic=topic_key,
                status="unavailable",
                message=(
                    "The safety assistant is not configured for this deployment. "
                    "Please talk to a trusted adult, teacher, or school "
                    "counsellor for help."
                ),
            )

        # Apply reliability guards. Production PostgreSQL quotas are shared
        # across Vercel instances; in-memory caps remain for isolated tests.
        from app.ai.reliability import get_breaker, get_caps

        breaker = get_breaker()
        if breaker.is_open:
            return SafetyAssistantResult(
                answer=self._deterministic_fallback(topic_key),
                topic=topic_key,
                status="error",
                message=(
                    "The safety assistant is temporarily paused. Please try "
                    "again later, or speak with a trusted adult."
                ),
            )

        persistent_quota = db is not None and db.get_bind().dialect.name == "postgresql"
        if persistent_quota:
            from app.core.ratelimit import persistent_ai_quota_check

            daily_allowed, user_allowed = persistent_ai_quota_check(
                db,
                user_id,
                self._daily_limit or 200,
                self._user_hourly_limit or 20,
            )
        else:
            caps = get_caps(
                daily_limit=self._daily_limit or float("inf"),
                user_hourly_limit=self._user_hourly_limit or float("inf"),
            )
            daily_allowed = not caps.daily_exceeded
            user_allowed = not caps.user_hourly_exceeded_map(0)

        if not daily_allowed:
            return SafetyAssistantResult(
                answer=self._deterministic_fallback(topic_key),
                topic=topic_key,
                status="error",
                message=(
                    "The daily safety-assistant limit is reached. Please try "
                    "again tomorrow, or speak with a trusted adult."
                ),
            )
        if not user_allowed:
            return SafetyAssistantResult(
                answer=self._deterministic_fallback(topic_key),
                topic=topic_key,
                status="error",
                message=(
                    "The hourly safety-assistant limit is reached. Please try "
                    "again later, or speak with a trusted adult."
                ),
            )

        # Call Groq with the redacted context (assistant-specific client:
        # the feature-25 explainer is typed for scan-findings contexts and
        # its schema/prompt do not fit Q&A).
        if not persistent_quota:
            caps.record_call(0)
        outcome: AiCallOutcome = self._explainer.answer_question(context)

        if isinstance(outcome, AiExplanationOk):
            breaker.record_success()
            answer = outcome.text[:MAX_RESPONSE_CHARS]
            # Append a trusted-adult recommendation.
            answer += self._trusted_adult_note()
            return SafetyAssistantResult(
                answer=answer,
                topic=topic_key,
                status="ok",
                message="Here is some guidance based on your question.",
            )

        failure: AiExplanationFailed = outcome
        breaker.record_failure()
        return SafetyAssistantResult(
            answer=self._deterministic_fallback(topic_key),
            topic=topic_key,
            status="error",
            message=(
                f"The safety assistant is unavailable "
                f"({failure.message}). Please speak with a trusted adult."
            ),
        )

    # -- internal helpers ---------------------------------------------------

    @staticmethod
    def _deterministic_fallback(topic: str | None) -> str:
        """Return a safe, topic-aware fallback when AI is unavailable."""
        base = (
            "I'm not able to give you a detailed answer right now, but here's "
            "what to keep in mind: never share passwords, one-time codes, or "
            "personal information with anyone online. If something feels off, "
            "pause and check with a trusted adult — a parent, teacher, or "
            "school counsellor — before you reply or click anything."
        )
        if topic == "suspicious_messages":
            return (
                "If a message asks for passwords, codes, or personal details, "
                "never share them. Legitimate organisations will never ask for "
                "your OTP or password in a message. " + base
            )
        if topic == "suspicious_links":
            return (
                "Don't click links that look strange or come from people you "
                "don't know. Type the official website address yourself instead "
                "of following the link. " + base
            )
        if topic == "account_security":
            return (
                "Use strong, unique passwords and turn on two-step verification "
                "where available. Never share your password or OTP with anyone. " + base
            )
        if topic == "privacy":
            return (
                "Think before you share. Don't post your address, phone number, "
                "school, or daily routine publicly. Check your privacy settings "
                "regularly. " + base
            )
        if topic == "cyberbullying":
            return (
                "If someone is being mean or threatening online, don't reply. "
                "Save any evidence, block the person, and tell a trusted adult. "
                "You don't have to deal with this alone. " + base
            )
        if topic == "safe_reporting":
            return (
                "Report suspicious messages through your school's official "
                "channel or tell a trusted adult. Don't forward the message to "
                "others — that can spread the problem. Keep the original "
                "message so it can be reviewed. " + base
            )
        return base

    @staticmethod
    def _trusted_adult_note() -> str:
        return (
            "\n\nRemember: if you're ever unsure or something feels wrong, "
            "talk to a trusted adult — a parent, teacher, or school "
            "counsellor. You don't have to figure this out alone."
        )
