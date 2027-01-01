"""Privacy-boundary tests for Feature 40 safety assistant.

Verifies that synthetic canary data (emails, credentials, OTPs, raw URLs,
domains, phone numbers, PII) is redacted before reaching the AI provider.
No real user data is used — all inputs are fictional synthetic data.
"""

import json

import httpx

from app.services.ai.assistant import (
    AssistantExplainer,
    build_assistant_explainer,
)
from app.services.safety_assistant.utils import build_redacted_context

BASE_URL = "https://provider.invalid/v1"

REDACTED_CONTEXT = {
    "question": "Someone asked for my login code. Is that safe?",
    "topic": "account_security",
    "source": "safety_assistant",
}


def chat_envelope(content) -> httpx.Response:
    """A chat-completions envelope whose message content is `content`."""
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def good_answer_payload(**overrides) -> str:
    payload = {"answer": "Never share your OTP with anyone."}
    payload.update(overrides)
    return json.dumps(payload)


def make_explainer(handler, *, api_key="test-key", model="test-model", max_retries=0):
    calls: list[httpx.Request] = []

    def counting_handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return handler(request)

    explainer = AssistantExplainer(
        api_key=api_key,
        base_url=BASE_URL,
        model=model,
        timeout_s=1.0,
        max_retries=max_retries,
        transport=httpx.MockTransport(counting_handler),
        sleep=lambda _seconds: None,
    )
    return explainer, calls


def _sent_question(calls: list[httpx.Request]) -> str:
    """Extract the question text sent in the provider request body."""
    body = json.loads(calls[0].content)
    user_content = body["messages"][1]["content"]
    # user_content is the redacted-context JSON string embedded in the prompt.
    return user_content


# --------------------------------------------------------------------------- #
# Redaction of synthetic canary data
# --------------------------------------------------------------------------- #


def test_email_is_redacted_before_provider():
    result = build_redacted_context(
        question="Contact me at alice.smith@example.org about this.",
        topic="general",
    )
    assert "[EMAIL]" in result["question"]
    assert "alice.smith@example.org" not in result["question"]
    assert "example.org" not in result["question"]


def test_bare_domain_is_redacted_before_provider():
    result = build_redacted_context(
        question="Visit suspicious-domain.com for details.",
        topic="general",
    )
    assert "[DOMAIN]" in result["question"]
    assert "suspicious-domain.com" not in result["question"]


def test_url_is_redacted_before_provider():
    result = build_redacted_context(
        question="Check https://evil.example.com/login now.",
        topic="general",
    )
    assert "[LINK]" in result["question"]
    assert "evil.example.com" not in result["question"]
    assert "https://" not in result["question"]


def test_password_cue_is_redacted_before_provider():
    result = build_redacted_context(
        question="My password is hunter2 and I need help.",
        topic="account_security",
    )
    assert "[CREDENTIAL]" in result["question"]
    assert "hunter2" not in result["question"]
    assert "password" not in result["question"]


def test_otp_cue_is_redacted_before_provider():
    result = build_redacted_context(
        question="The OTP is 123456, someone texted me.",
        topic="account_security",
    )
    assert "[CREDENTIAL]" in result["question"]
    assert "123456" not in result["question"]


def test_phone_number_is_redacted_before_provider():
    result = build_redacted_context(
        question="Call me at +1-555-123-4567 about this.",
        topic="general",
    )
    assert "[PHONE]" in result["question"]
    assert "555" not in result["question"]
    assert "+1-555-123-4567" not in result["question"]


def test_multiple_pii_types_all_redacted():
    result = build_redacted_context(
        question=(
            "Email alice@example.org, call +1-555-000-0000, visit "
            "https://evil.example.com, my password is secret123, OTP is 999."
        ),
        topic="general",
    )
    q = result["question"]
    assert "[EMAIL]" in q
    assert "[PHONE]" in q
    assert "[LINK]" in q
    assert "[CREDENTIAL]" in q
    assert "alice@example.org" not in q
    assert "+1-555-000-0000" not in q
    assert "evil.example.com" not in q
    assert "secret123" not in q
    assert "999" not in q


def test_question_is_truncated_to_context_limit():
    long_q = "a" * 1000
    result = build_redacted_context(question=long_q, topic="general")
    assert len(result["question"]) <= 500


# --------------------------------------------------------------------------- #
# Provider request contract: redaction flows through to the wire
# --------------------------------------------------------------------------- #


def test_provider_request_contains_only_redacted_context():
    explainer, calls = make_explainer(lambda request: chat_envelope(good_answer_payload()))
    explainer.answer_question(REDACTED_CONTEXT)
    assert len(calls) == 1
    user_content = _sent_question(calls)
    # Context JSON should contain only safe fields.
    assert '"source": "safety_assistant"' in user_content
    # Raw question text should not contain PII patterns.
    assert "login code" in user_content  # benign question content is fine
    assert "raw_user_text" not in user_content


def test_provider_request_has_no_raw_urls():
    # Redact first (as the service layer does), then send to the provider.
    redacted = build_redacted_context(
        question="Visit https://phish.example.com/login immediately!",
        topic="suspicious_links",
    )
    explainer, calls = make_explainer(lambda request: chat_envelope(good_answer_payload()))
    explainer.answer_question(redacted)
    user_content = _sent_question(calls)
    assert "[LINK]" in user_content
    assert "phish.example.com" not in user_content
    assert "https://" not in user_content


def test_provider_request_has_no_raw_credentials():
    redacted = build_redacted_context(
        question="My password is LetMeIn123 and OTP is 000000.",
        topic="account_security",
    )
    explainer, calls = make_explainer(lambda request: chat_envelope(good_answer_payload()))
    explainer.answer_question(redacted)
    user_content = _sent_question(calls)
    assert "[CREDENTIAL]" in user_content
    assert "LetMeIn123" not in user_content
    assert "000000" not in user_content


def test_provider_request_has_no_raw_email():
    redacted = build_redacted_context(
        question="Email admin@school.edu about the issue.",
        topic="general",
    )
    explainer, calls = make_explainer(lambda request: chat_envelope(good_answer_payload()))
    explainer.answer_question(redacted)
    user_content = _sent_question(calls)
    assert "[EMAIL]" in user_content
    assert "admin@school.edu" not in user_content


def test_provider_request_has_no_raw_phone():
    redacted = build_redacted_context(
        question="Call +44-20-7946-0958 for help.",
        topic="general",
    )
    explainer, calls = make_explainer(lambda request: chat_envelope(good_answer_payload()))
    explainer.answer_question(redacted)
    user_content = _sent_question(calls)
    assert "[PHONE]" in user_content
    assert "+44-20-7946-0958" not in user_content


# --------------------------------------------------------------------------- #
# Build-explainer factory
# --------------------------------------------------------------------------- #


def test_build_assistant_explainer_returns_configured_client():
    explainer = build_assistant_explainer(
        api_key="k", base_url=BASE_URL, model="m", timeout_s=1.0, max_retries=0
    )
    assert isinstance(explainer, AssistantExplainer)
    assert explainer.is_configured
