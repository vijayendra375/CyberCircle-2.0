"""Unit tests for consent-gated Groq classification and score fusion."""
import json

import httpx

from app.services.ai.classifier import GroqClassifier


def _transport(body: dict, status: int = 200) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/chat/completions")
        assert request.headers["authorization"] == "Bearer test-key"
        payload = json.loads(request.content)
        assert payload["messages"][1]["content"]
        return httpx.Response(status, json=body)
    return httpx.MockTransport(handler)


def _body(content: str) -> dict:
    return {"choices": [{"message": {"content": content}}]}


def test_classifier_returns_validated_result() -> None:
    classifier = GroqClassifier(
        "test-key", "https://api.groq.com/openai/v1", "test-model",
        transport=_transport(_body(json.dumps({
            "risk_score": 82, "confidence": 0.76,
            "explanation": "Multiple coercive indicators are present.",
            "indicators": ["credential solicitation", "urgency"],
        }))),
    )
    result = classifier.analyze("message", "Please share your OTP immediately.")
    assert result is not None
    assert result.risk_score == 82
    assert result.confidence == 0.76


def test_classifier_fails_closed_on_invalid_model_output() -> None:
    classifier = GroqClassifier(
        "test-key", "https://api.groq.com/openai/v1", "test-model",
        transport=_transport(_body('{"risk_score": 999, "confidence": 2, "explanation": ""}')),
    )
    assert classifier.analyze("url", "https://example.test") is None


def test_classifier_does_not_call_provider_without_credentials() -> None:
    classifier = GroqClassifier("", "https://api.groq.com/openai/v1", "")
    assert classifier.analyze("message", "hello") is None


def test_classifier_prompt_receives_pipeline_extraction() -> None:
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured.update(json.loads(request.content))
        return httpx.Response(200, json=_body(json.dumps({
            "risk_score": 64, "confidence": 0.7,
            "explanation": "The evidence indicates possible impersonation.",
            "indicators": ["authority claim"],
        })))

    classifier = GroqClassifier(
        "test-key", "https://api.groq.com/openai/v1", "test-model",
        transport=httpx.MockTransport(handler),
    )
    result = classifier.analyze(
        "message",
        "SBI account blocked. Verify KYC at a link.",
        {"risk_score": 48, "findings": [{"rule_id": "MSG.SIM_KYC"}]},
    )
    assert result is not None
    user_message = json.loads(captured["messages"][1]["content"])
    assert user_message["pipeline_extraction"]["risk_score"] == 48
    assert user_message["pipeline_extraction"]["findings"][0]["rule_id"] == "MSG.SIM_KYC"



def test_classifier_bounds_long_content_and_pipeline_context() -> None:
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured.update(json.loads(request.content))
        return httpx.Response(200, json=_body(json.dumps({
            "risk_score": 40, "confidence": 0.5,
            "explanation": "Some suspicious indicators are present.",
            "indicators": [],
        })))

    classifier = GroqClassifier(
        "test-key", "https://api.groq.com/openai/v1", "test-model",
        transport=httpx.MockTransport(handler),
    )
    result = classifier.analyze(
        "message",
        "A" * 5000,
        {"risk_score": 50, "findings": [
            {"rule_id": f"R{i}", "description": "B" * 500} for i in range(12)
        ]},
    )
    assert result is not None
    user_message = json.loads(captured["messages"][1]["content"])
    assert len(user_message["submitted_content"]) <= 2400
    assert len(user_message["pipeline_extraction"]["findings"]) == 5
    assert all(len(f["description"]) <= 100 for f in user_message["pipeline_extraction"]["findings"])
    assert captured["max_tokens"] == 160

def test_classifier_redacts_personal_information_before_provider_request() -> None:
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured.update(json.loads(request.content))
        return httpx.Response(200, json=_body(json.dumps({
            "risk_score": 35, "confidence": 0.6,
            "explanation": "The content contains a suspicious request.",
            "indicators": ["suspicious request"],
        })))

    classifier = GroqClassifier(
        "test-key", "https://api.groq.com/openai/v1", "test-model",
        transport=httpx.MockTransport(handler),
    )
    submitted = (
        "My name is Rahul Sharma. Email me at rahul@example.test or call "
        "+1 555 010 1234. Check https://example.test/account?token=secret123"
    )
    result = classifier.analyze("message", submitted)
    assert result is not None
    user_message = json.loads(captured["messages"][1]["content"])
    sent = user_message["submitted_content"]
    for private_fragment in (
        "Rahul Sharma", "rahul@example.test", "555 010 1234",
        "token=secret123", "/account",
    ):
        assert private_fragment not in sent
    assert "[REDACTED:NAME]" in sent
    assert "[REDACTED:EMAIL]" in sent
    assert "[REDACTED:PHONE]" in sent
    assert "[LINK: https://example.test]" in sent
