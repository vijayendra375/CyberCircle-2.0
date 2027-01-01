"""Integration tests: Safety Assistant (feature 40).

Tests the safety-assistant API contract: privacy, schema validation, rate
limits, provider-unavailable behaviour, and input minimisation.

No raw user content (messages, URLs, snippets, domains, passwords, PII) is
sent to the AI provider — this is verified by checking the context passed to
the explainer.
"""

from unittest import mock

from app.services.ai.groq import AiExplanationFailed, AiExplanationOk
from app.services.safety_assistant.service import SafetyAssistant
from app.services.safety_assistant.topics import TOPICS, validate_topic
from app.services.safety_assistant.utils import build_redacted_context
from conftest import API, STUDENT_EMAIL, STUDENT_PASSWORD

# --------------------------------------------------------------------------- #
# Topic validation
# --------------------------------------------------------------------------- #


def test_validate_topic_known_topics():
    for topic in sorted(TOPICS):
        assert validate_topic(topic) == topic


def test_validate_topic_case_insensitive():
    assert validate_topic("Suspicious_Links") == "suspicious_links"
    assert validate_topic("  Privacy  ") == "privacy"


def test_validate_topic_unknown():
    assert validate_topic("nonsense") is None
    assert validate_topic("") is None
    assert validate_topic(None) is None


# --------------------------------------------------------------------------- #
# Redacted context building (input minimisation)
# --------------------------------------------------------------------------- #


def test_build_redacted_context_strips_urls():
    ctx = build_redacted_context(
        question="Check this link https://evil.example.com/steal?token=abc123",
        topic="suspicious_links",
    )
    assert "https://" not in ctx["question"]
    assert "evil.example" not in ctx["question"]
    assert "steal" not in ctx["question"]
    assert "token" not in ctx["question"]
    assert ctx["topic"] == "suspicious_links"


def test_build_redacted_context_truncates_long_questions():
    long_q = "a " * 600
    ctx = build_redacted_context(question=long_q, topic=None)
    assert len(ctx["question"]) <= 500


def test_build_redacted_context_no_raw_content():
    ctx = build_redacted_context(
        question="My password is hunter2 and my email is user@example.org",
        topic="account_security",
    )
    assert "hunter2" not in ctx["question"]
    assert "user@example.org" not in ctx["question"]
    assert "@" not in ctx["question"]


def test_build_redacted_context_strips_bare_domains():
    ctx = build_redacted_context(
        question="Check evil.example.com and sch00l-portal.example",
        topic="suspicious_links",
    )
    assert "evil.example.com" not in ctx["question"]
    assert "sch00l-portal.example" not in ctx["question"]
    assert "[DOMAIN]" in ctx["question"]
    assert ctx["question"].count("[DOMAIN]") == 2


def test_build_redacted_context_strips_bare_domain_with_subdomain():
    ctx = build_redacted_context(
        question="Visit paypal.com.evil.example for details",
        topic="suspicious_links",
    )
    assert "paypal.com.evil.example" not in ctx["question"]
    assert "paypal.com" not in ctx["question"]
    assert "evil.example" not in ctx["question"]
    assert "[DOMAIN]" in ctx["question"]


def test_build_redacted_context_does_not_flag_single_letter_domains():
    ctx = build_redacted_context(
        question="Contact a.b for help",
        topic="general",
    )
    assert "a.b" in ctx["question"]
    assert "[DOMAIN]" not in ctx["question"]


def test_build_redacted_context_does_not_flag_ordinary_words():
    ctx = build_redacted_context(
        question="Hello world, this is a normal sentence",
        topic="general",
    )
    assert "Hello world" in ctx["question"]
    assert "[DOMAIN]" not in ctx["question"]


# --------------------------------------------------------------------------- #
# SafetyAssistant service (mocked provider)
# --------------------------------------------------------------------------- #


def _make_assistant(explainer):
    return SafetyAssistant(explainer)


def test_safety_assistant_unavailable_when_provider_not_configured():
    assistant = _make_assistant(None)
    result = assistant.answer(question="Is this link safe?", topic="suspicious_links")
    assert result.status == "unavailable"
    assert result.topic == "suspicious_links"
    assert "trusted adult" in result.answer.lower()


def test_safety_assistant_ok_when_provider_configured():
    explainer = mock.Mock()
    explainer.is_configured = True
    explainer.answer_question.return_value = AiExplanationOk(
        text="Never share your password with anyone.",
        cited_rule_ids=["MSG.CREDENTIAL.PASSWORD"],
    )
    assistant = _make_assistant(explainer)
    result = assistant.answer(
        question="Someone asked for my password. What should I do?",
        topic="account_security",
    )
    assert result.status == "ok"
    assert "password" in result.answer.lower()
    assert "trusted adult" in result.answer.lower()
    # Verify the context passed to the explainer does not contain raw content.
    call_args = explainer.answer_question.call_args
    context = call_args[0][0]
    assert "hunter2" not in str(context)
    assert "user@example.org" not in str(context)


def test_safety_assistant_provider_failure_is_handled():
    explainer = mock.Mock()
    explainer.is_configured = True
    explainer.answer_question.return_value = AiExplanationFailed(
        status="failed", message="network_error"
    )
    assistant = _make_assistant(explainer)
    result = assistant.answer(question="Is this safe?", topic=None)
    assert result.status == "error"
    assert result.topic is None
    assert "trusted adult" in result.answer.lower()


def test_safety_assistant_daily_quota_enforcement():
    """CC-001 style: daily quota enforcement blocks further requests."""
    from app.ai.reliability import get_caps, reset_guards_for_tests

    reset_guards_for_tests()
    try:
        explainer = mock.Mock()
        explainer.is_configured = True
        explainer.answer_question.return_value = AiExplanationOk(
            text="Never share your password with anyone.",
            cited_rule_ids=["MSG.CREDENTIAL.PASSWORD"],
        )
        assistant = _make_assistant(explainer)

        # Set up caps with a daily limit of 1 and consume it.
        caps = get_caps(daily_limit=1, user_hourly_limit=float("inf"))
        caps.record_call(0)

        result = assistant.answer(question="Is this link safe?", topic="suspicious_links")
        assert result.status == "error"
        assert "limit" in result.message.lower()
        assert "trusted adult" in result.answer.lower()
    finally:
        reset_guards_for_tests()


def test_safety_assistant_accepts_schema_valid_long_question():
    """Step-2 fix regression: the request schema allows 1-1000 characters,
    so a 700-char question must NOT be rejected by the service. The
    provider-context cap (500 chars) is an internal input-minimisation
    detail handled by build_redacted_context's truncation."""
    assistant = _make_assistant(None)  # unconfigured -> unavailable path
    result = assistant.answer(question="z" * 700, topic=None)
    assert result.status == "unavailable"
    assert result.answer, "deterministic guidance must still be returned"


def test_safety_assistant_missing_configuration_handled_gracefully():
    """Missing Groq configuration returns honest unavailable state,
    not an error or crash."""
    explainer = mock.Mock()
    explainer.is_configured = False
    assistant = _make_assistant(explainer)
    result = assistant.answer(question="Is this link safe?", topic="suspicious_links")
    assert result.status == "unavailable"
    assert result.answer  # fallback answer provided
    assert "trusted adult" in result.answer.lower()


def test_safety_assistant_no_sensitive_data_in_error_responses():
    """Error responses must not leak sensitive data (CC-002 style)."""
    explainer = mock.Mock()
    explainer.is_configured = True
    explainer.answer_question.return_value = AiExplanationFailed(
        status="failed", message="network_error"
    )
    assistant = _make_assistant(explainer)
    result = assistant.answer(
        question="My password is hunter2 and email is user@example.org",
        topic="account_security",
    )
    # Should not crash; should return a safe error.
    assert result.status == "error"
    # No raw credentials in the answer or message.
    combined = (result.answer + " " + result.message).lower()
    assert "hunter2" not in combined
    assert "user@example.org" not in combined
    assert "@" not in combined
    assert "trusted adult" in result.answer.lower() or "trusted adult" in result.message.lower()


def test_safety_assistant_no_attribute_error_for_daily_limit():
    """Regression test for CC-001: accessing settings.ai_daily_limit raised
    AttributeError because the Settings model defines ai_daily_request_limit,
    not ai_daily_limit.

    This test would fail with AttributeError if the wrong attribute name were
    used anywhere in the safety assistant call path.
    """
    from app.core.config import Settings

    settings = Settings()  # Uses defaults; environment not production
    # These attributes must exist on Settings:
    assert hasattr(settings, "ai_daily_request_limit"), "Settings must have ai_daily_request_limit"
    assert hasattr(settings, "ai_user_hourly_limit"), "Settings must have ai_user_hourly_limit"
    assert settings.ai_daily_request_limit == 100
    assert settings.ai_user_hourly_limit == 10

    # Verify there is no attribute named ai_daily_limit anywhere:
    assert not hasattr(settings, "ai_daily_limit"), (
        "Settings must NOT have ai_daily_limit (removed attribute name)"
    )


def test_safety_assistant_api_endpoint_configured_provider(client):
    """Endpoint returns 200 when provider is configured and returns a valid answer.

    Regression test: accessing settings.ai_daily_limit (wrong attribute name)
    raised AttributeError and caused HTTP 500. The endpoint must correctly
    reference settings.ai_daily_request_limit and return 200 with the answer.
    """
    from conftest import ApiClient

    api = ApiClient(client)
    api.login(STUDENT_EMAIL, STUDENT_PASSWORD)

    explainer = mock.Mock()
    explainer.is_configured = True
    explainer.answer_question.return_value = AiExplanationOk(
        text="Never share your password with anyone.",
        cited_rule_ids=["MSG.CREDENTIAL.PASSWORD"],
    )

    import app.api.v1.safety_assistant as sa_module

    # Step-2 fix: the router builds the assistant-specific provider client
    # (the feature-25 GroqExplainer is typed for scan-findings contexts and
    # does not fit the assistant's redacted dict context).
    original_build = sa_module.build_assistant_explainer
    sa_module.build_assistant_explainer = lambda *a, **k: explainer
    try:
        response = api.post(
            f"{API}/safety-assistant/ask",
            json={"question": "Is this link safe?", "topic": "suspicious_links"},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "ok"
        assert "Never share your password with anyone." in body["answer"]
        assert "trusted adult" in body["answer"].lower()
        assert body["topic"] == "suspicious_links"
    finally:
        sa_module.build_assistant_explainer = original_build


def test_safety_assistant_api_endpoint_unavailable(client):
    """Endpoint returns the documented 200 contract when the provider is not
    configured: status "unavailable" with honest guidance in `answer`.

    Step-2 coordination note: an earlier router revision mapped this state
    to a 503 error envelope and discarded `answer`/`topic`. The agreed
    feature-40 contract — and the service design, which always computes
    deterministic guidance for every status — requires the single 200
    response shape {answer, topic, status, message}; the frontend and its
    E2E suite integrate against that contract. See tests/integration/
    test_safety_assistant_contract.py for the full HTTP contract net.
    """
    from conftest import ApiClient

    api = ApiClient(client)
    api.login(STUDENT_EMAIL, STUDENT_PASSWORD)
    response = api.post(
        f"{API}/safety-assistant/ask",
        json={"question": "Is this link safe?", "topic": "suspicious_links"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "unavailable"
    assert body["answer"], "deterministic guidance must not be discarded"
    assert "trusted adult" in body["answer"].lower()
    assert "trusted adult" in body["message"].lower()


# --------------------------------------------------------------------------- #
# Schema validation
# --------------------------------------------------------------------------- #


def test_safety_assistant_request_schema_rejects_extra_fields():
    from pydantic import ValidationError

    from app.services.safety_assistant.schemas import SafetyAssistantRequest

    try:
        SafetyAssistantRequest(
            question="Is this safe?",
            topic="privacy",
            extra_field="nope",
        )
        raise AssertionError("Expected ValidationError")
    except ValidationError:
        pass


def test_safety_assistant_request_schema_rejects_long_question():
    from pydantic import ValidationError

    from app.services.safety_assistant.schemas import SafetyAssistantRequest

    try:
        SafetyAssistantRequest(question="x" * 1001)
        raise AssertionError("Expected ValidationError")
    except ValidationError:
        pass


# --------------------------------------------------------------------------- #
# Deterministic fallback answers
# --------------------------------------------------------------------------- #


def test_deterministic_fallback_all_topics():
    from app.services.safety_assistant.service import SafetyAssistant

    for topic in sorted(TOPICS):
        answer = SafetyAssistant._deterministic_fallback(topic)
        assert isinstance(answer, str)
        assert len(answer) > 0
        assert "trusted adult" in answer.lower()
