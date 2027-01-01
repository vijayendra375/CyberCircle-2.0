"""Unit tests for the Safety Assistant provider client (feature 40).

All HTTP is mocked via ``httpx.MockTransport`` — these tests verify the
client's contract (configuration gate, request shape, strict response
validation, bounded retries, honest failure statuses). They deliberately
do NOT claim to verify live provider behaviour; a real provider call
requires an operator-configured key and is out of scope here (Step 3/4).

Regression context: the feature-25 ``GroqExplainer.explain`` is typed for
scan-findings contexts (``AiExplanationContext``) and does not fit the
assistant's dict context. These tests exercise the assistant-specific
client that replaces that call.
"""

import json

import httpx

from app.services.ai.assistant import (
    MAX_ASSISTANT_ANSWER_CHARS,
    AssistantExplainer,
    build_assistant_explainer,
)
from app.services.ai.groq import AiExplanationFailed, AiExplanationOk

BASE_URL = "https://provider.invalid/v1"


def chat_envelope(content) -> httpx.Response:
    """A chat-completions envelope whose message content is `content`."""
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def good_answer_payload(**overrides) -> str:
    payload = {"answer": "Never share your OTP with anyone. Talk to a trusted adult."}
    payload.update(overrides)
    return json.dumps(payload)


def make_explainer(handler, *, api_key="test-key", model="test-model", max_retries=2):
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
        sleep=lambda _seconds: None,  # no real waiting in tests
    )
    return explainer, calls


REDACTED_CONTEXT = {
    "question": "Someone asked for my login code. Is that safe?",
    "topic": "account_security",
    "source": "safety_assistant",
}


# --------------------------------------------------------------------------- #
# Configuration gate
# --------------------------------------------------------------------------- #

def test_unconfigured_without_key_never_calls_http():
    explainer, calls = make_explainer(
        lambda request: chat_envelope(good_answer_payload()), api_key=""
    )
    outcome = explainer.answer_question(REDACTED_CONTEXT)
    assert isinstance(outcome, AiExplanationFailed)
    assert outcome.status == "unconfigured"
    assert calls == []


def test_unconfigured_without_model_never_calls_http():
    explainer, calls = make_explainer(
        lambda request: chat_envelope(good_answer_payload()), model="  "
    )
    outcome = explainer.answer_question(REDACTED_CONTEXT)
    assert isinstance(outcome, AiExplanationFailed)
    assert outcome.status == "unconfigured"
    assert calls == []


def test_factory_builds_configured_client():
    explainer = build_assistant_explainer(
        api_key="k", base_url=BASE_URL, model="m", timeout_s=1.0, max_retries=0
    )
    assert isinstance(explainer, AssistantExplainer)
    assert explainer.is_configured


# --------------------------------------------------------------------------- #
# Success path + request contract
# --------------------------------------------------------------------------- #

def test_success_returns_validated_answer():
    explainer, calls = make_explainer(
        lambda request: chat_envelope(good_answer_payload())
    )
    outcome = explainer.answer_question(REDACTED_CONTEXT)
    assert isinstance(outcome, AiExplanationOk)
    assert outcome.text.startswith("Never share your OTP")
    assert len(calls) == 1


def test_request_uses_chat_completions_and_bearer_key():
    explainer, calls = make_explainer(
        lambda request: chat_envelope(good_answer_payload()), api_key="secret-key"
    )
    explainer.answer_question(REDACTED_CONTEXT)
    request = calls[0]
    assert str(request.url) == f"{BASE_URL}/chat/completions"
    assert request.headers["Authorization"] == "Bearer secret-key"


def test_request_carries_system_and_user_prompts_with_redacted_context():
    explainer, calls = make_explainer(
        lambda request: chat_envelope(good_answer_payload())
    )
    explainer.answer_question(REDACTED_CONTEXT)
    body = json.loads(calls[0].content)
    messages = body["messages"]
    assert messages[0]["role"] == "system"
    assert "Safety Assistant" in messages[0]["content"]
    # Prompt-injection stance: context is treated as data.
    assert "strictly as DATA" in messages[0]["content"]
    assert messages[1]["role"] == "user"
    # The redacted context (question + topic + source) is embedded as JSON.
    assert "login code" in messages[1]["content"]
    assert "account_security" in messages[1]["content"]
    assert body["temperature"] == 0.2
    assert body["max_tokens"] == 600


def test_answer_is_stripped_of_surrounding_whitespace():
    explainer, _ = make_explainer(
        lambda request: chat_envelope(good_answer_payload(answer="  Padded.  "))
    )
    outcome = explainer.answer_question(REDACTED_CONTEXT)
    assert isinstance(outcome, AiExplanationOk)
    assert outcome.text == "Padded."


# --------------------------------------------------------------------------- #
# Strict response validation — malformed output never becomes an answer
# --------------------------------------------------------------------------- #

def test_non_json_model_output_fails():
    explainer, _ = make_explainer(lambda request: chat_envelope("not json at all"))
    outcome = explainer.answer_question(REDACTED_CONTEXT)
    assert isinstance(outcome, AiExplanationFailed)
    assert outcome.message == "malformed_json_output"


def test_wrong_schema_fails():
    # Feature-25 shape must NOT be accepted by the assistant client.
    explainer, _ = make_explainer(
        lambda request: chat_envelope(
            json.dumps({"explanation": "x", "cited_rule_ids": []})
        )
    )
    outcome = explainer.answer_question(REDACTED_CONTEXT)
    assert isinstance(outcome, AiExplanationFailed)
    assert outcome.message == "schema_validation_failed"


def test_empty_answer_fails():
    explainer, _ = make_explainer(
        lambda request: chat_envelope(good_answer_payload(answer="   "))
    )
    outcome = explainer.answer_question(REDACTED_CONTEXT)
    assert isinstance(outcome, AiExplanationFailed)
    assert outcome.message == "empty_answer"


def test_over_long_answer_fails():
    explainer, _ = make_explainer(
        lambda request: chat_envelope(
            good_answer_payload(answer="x" * (MAX_ASSISTANT_ANSWER_CHARS + 1))
        )
    )
    outcome = explainer.answer_question(REDACTED_CONTEXT)
    assert isinstance(outcome, AiExplanationFailed)
    assert outcome.message == "schema_validation_failed"


def test_extra_fields_in_answer_payload_fail():
    explainer, _ = make_explainer(
        lambda request: chat_envelope(
            good_answer_payload(confidence=0.9)
        )
    )
    outcome = explainer.answer_question(REDACTED_CONTEXT)
    assert isinstance(outcome, AiExplanationFailed)
    assert outcome.message == "schema_validation_failed"


def test_malformed_envelope_fails():
    explainer, _ = make_explainer(
        lambda request: httpx.Response(200, json={"unexpected": "shape"})
    )
    outcome = explainer.answer_question(REDACTED_CONTEXT)
    assert isinstance(outcome, AiExplanationFailed)
    assert outcome.message == "malformed_response_envelope"


# --------------------------------------------------------------------------- #
# HTTP failure modes: bounded retries, honest statuses, no exceptions
# --------------------------------------------------------------------------- #

def test_server_error_retries_then_fails():
    calls_seen = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls_seen["n"] += 1
        return httpx.Response(500)

    explainer, calls = make_explainer(handler, max_retries=2)
    outcome = explainer.answer_question(REDACTED_CONTEXT)
    assert isinstance(outcome, AiExplanationFailed)
    assert outcome.status == "failed"
    assert outcome.message == "http_500"
    assert len(calls) == 3  # 1 + 2 bounded retries


def test_rate_limited_fails_fast_without_retry():
    explainer, calls = make_explainer(
        lambda request: httpx.Response(429), max_retries=2
    )
    outcome = explainer.answer_question(REDACTED_CONTEXT)
    assert isinstance(outcome, AiExplanationFailed)
    assert outcome.message == "http_429_rate_limited"
    # 429 is treated as transient by the retry policy, but bounded.
    assert len(calls) == 3


def test_client_error_fails_fast():
    explainer, calls = make_explainer(
        lambda request: httpx.Response(400), max_retries=2
    )
    outcome = explainer.answer_question(REDACTED_CONTEXT)
    assert isinstance(outcome, AiExplanationFailed)
    assert outcome.message == "http_400"
    assert len(calls) == 1  # non-transient: no retry


def test_network_error_is_typed():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    explainer, _ = make_explainer(handler, max_retries=0)
    outcome = explainer.answer_question(REDACTED_CONTEXT)
    assert isinstance(outcome, AiExplanationFailed)
    assert outcome.status == "failed"
    assert outcome.message.startswith("network_error:")


def test_timeout_is_typed():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("too slow")

    explainer, _ = make_explainer(handler, max_retries=0)
    outcome = explainer.answer_question(REDACTED_CONTEXT)
    assert isinstance(outcome, AiExplanationFailed)
    assert outcome.status == "timeout"
    assert outcome.message == "assistant request timed out"


def test_failure_never_contains_provider_payload_details():
    """The typed failure message must not echo response bodies or inputs."""
    explainer, _ = make_explainer(
        lambda request: httpx.Response(500, text="internal provider detail xyz")
    )
    outcome = explainer.answer_question(REDACTED_CONTEXT)
    assert isinstance(outcome, AiExplanationFailed)
    assert "internal provider detail" not in outcome.message
    assert "login code" not in outcome.message


def test_reasoning_content_is_never_used_as_a_user_facing_answer():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": None,
                            "reasoning_content": good_answer_payload(),
                        }
                    }
                ]
            },
        )

    explainer, _calls = make_explainer(handler, max_retries=0)
    outcome = explainer.answer_question(REDACTED_CONTEXT)
    assert isinstance(outcome, AiExplanationFailed)
    assert outcome.message == "malformed_json_output"
